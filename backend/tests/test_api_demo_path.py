"""The section 15 demo script, end to end through the HTTP API (in-memory database)."""

import json
import os
from collections.abc import Iterator

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DEMO_MODE"] = "true"
os.environ["APP_ENV"] = "demo"

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.paths import SEED_DIR
from tests.conftest import login_as

client = login_as(TestClient(app), "owner")
LINDNER = (SEED_DIR / "transcripts" / "cafe_lindner.vtt").read_text(encoding="utf-8")


def sse(method: str, url: str) -> list[dict[str, object]]:
    with client.stream(method, url) as r:
        assert r.status_code == 200
        return [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]


@pytest.fixture(scope="module", autouse=True)
def fresh() -> Iterator[None]:
    assert client.post("/demo/reset").status_code == 200
    yield


def test_health_and_home() -> None:
    assert client.get("/health").json() == {"ok": True}
    assert client.get("/admin/health").json()["demo_mode"] is True
    home = client.get("/home").json()
    assert set(home["pipeline"]) >= {"new", "quote_sent", "in_progress"}
    assert home["kpis"]["seconds_to_rough"] is None  # nothing measured yet after reset


def test_templates_calculator_golden_table() -> None:
    params = {
        "length": "1600",
        "width": "800",
        "height": "750",
        "top_material": "oak",
        "top_thickness": "27",
        "base_type": "steel",
        "finish": "hard_wax_oil",
    }
    r = client.post("/templates/table/calculate", json={"params": params}).json()
    assert r["item"]["item_class"] == "GREEN"
    assert r["totals"]["net"] == "719.40"
    assert len(r["bom"]) == 6


def test_material_price_change_has_history() -> None:
    r = client.patch(
        "/materials/SW-OAK-GP-27", json={"price_net": "117.60", "source": "supplier list Jan 2027"}
    )
    assert r.json()["price_net"] == "117.60"
    hist = client.get("/materials/SW-OAK-GP-27/history").json()
    assert (hist[-1]["old"], hist[-1]["new"]) == ("112.00", "117.60")
    assert (
        client.patch("/materials/SW-OAK-GP-27", json={"price_net": "1", "source": " "}).status_code
        == 422
    )
    stale = client.get("/materials", params={"stale": True}).json()
    assert [m["material_id"] for m in stale] == ["GL-CURVED-6"]


def test_bulk_preview_does_not_apply() -> None:
    before = client.get("/materials", params={"q": "SW-BEECH-GP-27"}).json()[0]["price_net"]
    preview = client.post("/materials/bulk", json={"category": "solid_timber", "percent": "4"})
    assert preview.status_code == 200 and len(preview.json()) > 10
    after = client.get("/materials", params={"q": "SW-BEECH-GP-27"}).json()[0]["price_net"]
    assert before == after


def test_full_demo_path() -> None:  # noqa: PLR0915 - one story, kept in order on purpose
    # Meeting transcript: speakers, pseudonymised extraction, evidence, change of mind
    speakers = client.post("/enquiries/E-001/speakers", json={"raw": LINDNER}).json()
    assert speakers["speakers"] == ["Markus Weber", "Anna Lindner"]
    e = client.post(
        "/enquiries/E-001/transcript",
        json={"raw": LINDNER, "roles": {"Anna Lindner": "Customer", "Markus Weber": "Firm"}},
    ).json()
    reqs = e["extraction"]["requirements"]
    assert all(r["quote"] in e["extraction"]["rendered"] for r in reqs)
    assert any(r["customer_changed_mind"] and r["authoritative"] for r in reqs)
    assert "Anna" not in e["extraction"]["rendered"]
    assert client.get("/enquiries/E-001/requirements.pdf").content[:4] == b"%PDF"

    events = sse("GET", "/enquiries/E-001/extract")
    items = [ev["item"] for ev in events if ev.get("status") == "item"]
    classes = {i["template_id"]: (i["item_class"], i["quantity"]) for i in items}
    assert classes == {
        "counter": ("GREEN", 1),
        "shelf": ("GREEN", 8),
        "wall_panel": ("GREEN", 1),
        "display_case": ("YELLOW", 2),
    }
    rough = sse("GET", "/enquiries/E-001/rough")
    assert any(ev.get("status") == "done" and ev["rough"]["available"] for ev in rough)
    screening = client.post("/enquiries/E-001/screen").json()
    assert screening["outcome"] in ("ACCEPT", "ACCEPT_WITH_CONDITIONS", "SUGGEST_DECLINE")
    client.post("/enquiries/E-001/screening-decision", json={"decision": "proceed"})

    priced = sse("POST", "/enquiries/E-001/price")
    qid = next(ev["quote_id"] for ev in priced if ev.get("status") == "done")
    q = client.get(f"/quotes/{qid}").json()
    assert not q["sendable"] and len(q["open_items"]) == 1
    assert {s["key"] for s in q["suggestions"]} >= {"workshop_setup"}

    # T17 via HTTP: no send, no approval while yellow is open
    assert client.post(f"/quotes/{qid}/send").status_code == 422
    assert client.post(f"/quotes/{qid}/approve").status_code == 422

    display = q["open_items"][0]
    for line in [ln for ln in q["lines"] if ln["item_ref"] == display]:
        if "glass" in line["description"].lower():
            r = client.patch(
                f"/quotes/{qid}",
                json={"op": "remove_line", "line_id": line["line_id"], "reason": "custom glass"},
            )
            assert r.status_code == 200
    r = client.patch(
        f"/quotes/{qid}",
        json={
            "op": "add_manual",
            "item_ref": display,
            "description": "Custom toughened glass set",
            "qty": "2",
            "unit": "set",
            "unit_price": "640.00",
            "reason": "glazier quote 14 Dec",
        },
    )
    assert r.status_code == 200
    assert (
        client.patch(f"/quotes/{qid}", json={"op": "resolve_item", "item_ref": display}).status_code
        == 422
    )  # a note is required
    client.patch(
        f"/quotes/{qid}",
        json={"op": "resolve_item", "item_ref": display, "reason": "custom size measured on site"},
    )
    line = q["lines"][0]
    bad = client.patch(
        f"/quotes/{qid}", json={"op": "set_price", "line_id": line["line_id"], "value": "999"}
    )
    assert bad.status_code == 422
    client.patch(
        f"/quotes/{qid}",
        json={
            "op": "set_price",
            "line_id": line["line_id"],
            "value": "999",
            "reason": "veneer surcharge",
        },
    )
    q = client.patch(
        f"/quotes/{qid}", json={"op": "add_suggestion", "key": "workshop_setup"}
    ).json()
    assert q["sendable"]
    assert any(
        o["field"] == "unit_price" and o["reason"] == "veneer surcharge" for o in q["overrides"]
    )

    # FREEZE, send, customer accepts
    q = client.post(f"/quotes/{qid}/approve").json()
    assert q["versions"][0]["version"] == 1 and q["status"] == "approved"
    # v3 (A1): the approval names a real, signed-in person with a role
    assert q["versions"][0]["frozen_by"] == "Demo Owner"
    approval = next(ev for ev in q["events"] if ev["kind"] == "owner_approved")
    assert (approval["user"], approval["user_id"], approval["role"]) == (
        "Demo Owner",
        "U-0001",
        "owner",
    )
    assert (
        client.patch(
            f"/quotes/{qid}",
            json={"op": "set_price", "line_id": line["line_id"], "value": "1", "reason": "x"},
        ).status_code
        == 422
    )
    q = client.post(f"/quotes/{qid}/send").json()
    tok = q["public_token"]
    public = client.get(f"/public/quote/{tok}").json()
    # regression (v3 audit): position titles are customer-facing strings, never raw item dicts
    assert all(isinstance(p["title"], str) for p in public["positions"])
    assert not any("item_ref" in p["title"] for p in public["positions"])
    assert public["net"] == q["totals"]["net"]
    assert client.get(f"/quotes/{qid}/pdf").content[:4] == b"%PDF"
    assert (
        client.post(f"/public/quote/{tok}/accept", json={"name": "", "agree": True}).status_code
        == 422
    )
    pid = client.post(
        f"/public/quote/{tok}/accept", json={"name": "Anna Lindner", "agree": True}
    ).json()["project_id"]

    # Capacity with the new project running
    cap = client.get("/capacity").json()
    assert pid in [p["id"] for p in cap["projects"]]
    take = client.post("/capacity/can-take", json={"enquiry_id": "E-009"}).json()
    assert take["earliest_start"] is not None

    # Site journal: four changes in one note (T13 end to end)
    note = (
        "One more shelf like the others, counter in oak instead of laminate, move the "
        "counter 50 cm to the left, add a mezzanine level"
    )
    project = client.post(f"/projects/{pid}/journal", json={"text": note}).json()
    lanes = [c["lane"] for c in project["changes"]]
    assert lanes == ["GREEN", "GREEN", "INCLUDED", "YELLOW"]
    shelf, _oak, move, mezz = project["changes"]
    assert move["delta"] == "0" or move["delta"] == "0.00"
    assert client.post(f"/changes/{mezz['id']}/approve-internal").status_code == 422
    project = client.post(f"/changes/{shelf['id']}/approve-internal").json()
    ctok = next(c["public_token"] for c in project["changes"] if c["id"] == shelf["id"])
    view = client.get(f"/public/change/{ctok}").json()
    assert view["price"] == shelf["delta"]
    client.post(f"/public/change/{ctok}/approve", json={"name": "Anna Lindner"})
    q = client.get(f"/quotes/{qid}").json()
    assert [v["version"] for v in q["versions"]] == [1, 2]

    # RECONCILE: invoice = v1 + approved deltas, edit needs a reason, deviation needs a reason
    inv = client.post(f"/projects/{pid}/invoice", json={"deduct_deposit": True}).json()
    assert inv["reconciliation"]["difference"] == "0.00"
    assert inv["reconciliation"]["passes"]
    assert inv["no_charge"][0]["change_id"] == move["id"]
    first = inv["lines"][0]["line_id"]
    assert (
        client.patch(
            f"/invoices/{inv['id']}", json={"op": "set_qty", "line_id": first, "value": "1"}
        ).status_code
        == 422
    )
    inv = client.patch(
        f"/invoices/{inv['id']}",
        json={"op": "set_qty", "line_id": first, "value": "1", "reason": "measured on site"},
    ).json()
    if inv["reconciliation"]["difference"] != "0.00":
        assert client.get(f"/invoices/{inv['id']}/pdf").status_code == 422
        client.patch(
            f"/invoices/{inv['id']}",
            json={"op": "set_reason", "reason": "measured quantity on site"},
        )
    assert client.get(f"/invoices/{inv['id']}/pdf").content[:4] == b"%PDF"
    assert "INV-" in client.get(f"/invoices/{inv['id']}/csv").text


def test_revision_review_on_seeded_project() -> None:
    project = client.get("/projects/P-005").json()
    pending = next(c for c in project["changes"] if c["gate"] == "BLOCKED")
    r = client.post(f"/changes/{pending['id']}/approve-internal")
    assert r.status_code == 422 and "Revision review" in r.json()["detail"]
    assert client.get("/projects/P-005").json()["in_revision_review"]
    assert client.post("/projects/P-005/revision-review/acknowledge").status_code == 200
    assert client.post(f"/changes/{pending['id']}/approve-internal").status_code == 200


def test_settings_preview_and_save() -> None:
    preview = client.post("/settings/preview", json={"labour": {"LR-JOURNEYMAN": "62"}}).json()
    assert all("difference" in p for p in preview)
    r = client.patch(
        "/settings",
        json={
            "settings": {
                "waste_by_class": {
                    "sheet": "0.10",
                    "solid_timber": "0.08",
                    "small_parts": "0.05",
                    "metal": "0.05",
                    "none": "0.00",
                }
            }
        },
    )
    assert r.json()["waste_by_class"]["sheet"] == "0.10"
    assert client.patch("/labour-rates", json={"labour": {"LR-NOPE": "1"}}).status_code == 422


def test_impact_benchmark_proof() -> None:
    assert (
        client.post(
            "/benchmark",
            json={"label": "Café counter", "manual_minutes": "0", "livequote_minutes": "5"},
        ).status_code
        == 422
    )
    rows = client.post(
        "/benchmark",
        json={
            "label": "Café counter",
            "manual_minutes": "240",
            "livequote_minutes": "12",
            "corrections": 2,
        },
    ).json()
    assert len(rows) == 1
    impact = client.get("/impact").json()
    assert [s["key"] for s in impact["scenarios"]] == ["baseline", "s1", "s2"]
    assert impact["measured"]["founder_hours_saved_per_week"] is not None
    sim = client.post("/impact/simulate", json={"overrides": {"gross_margin": "0.22"}}).json()
    assert sim["scenarios"][1]["net_profit"] != impact["scenarios"][1]["net_profit"]
    assert client.post("/impact/simulate", json={"overrides": {"win_rate": "x"}}).status_code == 422
    proof = client.get("/proof").json()
    assert proof["traceability"] and proof["not_yet"]
    assert proof["guard_counts"].get("screening_rule_fired", 0) > 0


def test_voice_in_demo_mode_uses_recorded_note() -> None:
    r = client.post("/enquiries/E-008/transcribe", data={"fixture": "enquiry_voice"})
    assert r.status_code == 200 and "Table 160" in r.json()["text"]
    assert client.post("/enquiries/E-008/transcribe", data={"fixture": "nope"}).status_code == 503


def test_csv_roundtrip() -> None:
    text = client.get("/materials-export.csv").text
    r = client.post("/materials/import", json={"csv": text}).json()
    assert r["created"] == 0 and r["updated"] > 100
    assert client.post("/materials/import", json={"csv": "a,b\n1,2"}).status_code == 422
