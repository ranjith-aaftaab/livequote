"""Read models for Home, Capacity, Impact and Proof. Deterministic, no LLM."""

import json
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.capacity.planner import (
    RESOURCES,
    Job,
    Phase,
    buffer_status,
    can_take,
    phases_from_labour,
    project_buffer,
    schedule,
)
from app.db.models import (
    BenchmarkEntry,
    ChangeRow,
    Enquiry,
    Event,
    PriceOverride,
    ProjectRow,
    Quote,
)
from app.domain.changes import Gate
from app.domain.state import build_ctx, materials, settings, today
from app.economics.model import (
    break_even,
    founder_hours_saved_per_week,
    load_config,
    monte_carlo,
    run_scenarios,
    tornado,
)
from app.paths import REPO_ROOT, REPORTS_DIR, SEED_DIR
from app.pricing.money import D

PIPELINE = ("new", "screened", "rough_sent", "quote_sent", "accepted", "in_progress", "invoiced")
GUARD_KINDS = {
    "missing_price": "Missing price: sending blocked",
    "missing_parameter": "Missing parameter: question drafted",
    "stale_price": "Stale price: item routed to a person",
    "injection_ignored": "Instruction inside customer text ignored",
    "schema_rejected": "LLM answer rejected by the schema",
    "evidence_quote_failed": "Requirement discarded: quote not found in transcript",
    "pii_redacted": "Personal data replaced before the LLM call",
    "revision_review_triggered": "Revision review triggered above 10 percent",
    "send_blocked_no_approval": "Send blocked: no owner approval",
    "send_blocked_open_items": "Approval blocked: open yellow items or unsourced lines",
}


def week_start() -> date:
    d = today()
    return d - timedelta(days=d.weekday())


def week_to_date(week: int) -> date:
    return week_start() + timedelta(weeks=week)


def capacity_settings(session: Session) -> tuple[dict[str, Decimal], Decimal, Decimal, str]:
    c = settings(session)["capacity"]
    cap = {r: D(c[r]) for r in RESOURCES}
    return cap, D(c["aggressive_factor"]), D(c["load_ceiling"]), str(c["buffer_method"])


def _seed_projects() -> list[dict[str, Any]]:
    data = json.loads((SEED_DIR / "projects.json").read_text(encoding="utf-8"))
    projects: list[dict[str, Any]] = data["projects"]
    return projects


def active_jobs(session: Session) -> list[Job]:
    jobs = [
        Job(
            p["id"],
            p["name"],
            tuple(Phase(ph["phase"], ph["resource"], D(ph["safe_hours"])) for ph in p["phases"]),
            p["start_week"],
        )
        for p in _seed_projects()
    ]
    for row in session.scalars(select(ProjectRow).order_by(ProjectRow.created_at)).all():
        labour = [lab for b in row.baseline for lab in b.get("labour", [])]
        if labour:
            jobs.append(Job(row.id, row.name, phases_from_labour(labour), 0))
    return jobs


def capacity_view(session: Session) -> dict[str, Any]:
    cap, factor, ceiling, method = capacity_settings(session)
    jobs = active_jobs(session)
    plan, placed = schedule(jobs, cap, factor, D(1), method)
    progress = {p["id"]: p["progress"] for p in _seed_projects()}
    weeks = 26
    projects = []
    for job, s in zip(jobs, placed, strict=True):
        prog = progress.get(job.job_id, {"chain_complete": "0", "buffer_used_hours": "0"})
        changes = session.scalars(
            select(ChangeRow).where(
                ChangeRow.project_id == job.job_id, ChangeRow.gate == Gate.CLIENT_APPROVED.value
            )
        ).all()
        change_hours = sum(
            (D(ln["qty"]) for c in changes for ln in c.data["lines"] if ln["unit"] == "h"), D(0)
        )
        used = D(prog["buffer_used_hours"]) + change_hours
        status = buffer_status(D(prog["chain_complete"]), used, s.buffer_hours)
        projects.append(
            {
                "id": job.job_id,
                "name": job.name,
                "start_week": s.start,
                "end_week": s.end,
                "buffer_weeks": s.buffer_weeks,
                "buffer_hours": str(s.buffer_hours),
                "buffer_used_hours": str(used),
                "chain_complete": prog["chain_complete"],
                "status": status.value,
                "phases": [
                    {
                        "phase": p.phase,
                        "resource": p.resource,
                        "hours": str(p.hours),
                        "weeks": list(p.weeks),
                    }
                    for p in plan.placements
                    if p.job_id == job.job_id
                ],
            }
        )
    window = range(0, weeks)
    neck, load = plan.bottleneck(window)
    return {
        "week0": week_start().isoformat(),
        "weeks": weeks,
        "resources": [
            {
                "resource": r,
                "capacity": str(cap[r]),
                "load": [str(plan.load[r][w]) for w in window],
                "utilisation": str(plan.utilisation(r, window)),
            }
            for r in RESOURCES
        ],
        "projects": projects,
        "bottleneck": neck,
        "bottleneck_load": str(load),
        "assumptions": [
            f"Aggressive durations are {factor:.0%} of the safe estimates.",
            f"Buffer method: {method.replace('_', ' ')}.",
            f"New jobs only use capacity below a {ceiling:.0%} load ceiling.",
            "Crew pace: founders 20 h, workshop 40 h, fitters 40 h per week per project.",
            "Project management is 10 percent of priced hours, assigned to the founders.",
            "Seed projects P-BAKERY and P-OPTIK are fictional.",
            "This is a simplified critical-chain model, not a promise of dates.",
        ],
    }


def can_take_view(session: Session, labour: list[dict[str, str]], title: str) -> dict[str, Any]:
    cap, factor, ceiling, method = capacity_settings(session)
    phases = phases_from_labour(labour)
    job = Job("NEW", title, phases)
    r = can_take(active_jobs(session), job, cap, factor, ceiling, method)
    return {
        "earliest_start": week_to_date(r.earliest_start_week).isoformat()
        if r.earliest_start_week is not None
        else None,
        "earliest_start_week": r.earliest_start_week,
        "end_week": r.end_week,
        "finish": week_to_date(r.end_week).isoformat() if r.end_week is not None else None,
        "bottleneck": r.bottleneck,
        "load_before": str(r.bottleneck_load_before),
        "load_after": str(r.bottleneck_load_after),
        "existing_projects_shifted": r.existing_projects_shifted,
        "buffer_hours": str(project_buffer(phases, factor, method)),
        "phases": [
            {"phase": p.phase, "resource": p.resource, "safe_hours": str(p.safe_hours)}
            for p in phases
        ],
    }


def _median_secs(values: list[int]) -> int | None:
    return int(median(values)) if values else None


def measured(session: Session) -> dict[str, Any]:
    enquiries = session.scalars(select(Enquiry)).all()

    def secs(a: datetime, b: datetime | None) -> int | None:
        if b is None:
            return None
        a = a if a.tzinfo else a.replace(tzinfo=UTC)
        b = b if b.tzinfo else b.replace(tzinfo=UTC)
        return int((b - a).total_seconds())

    rough = [s for e in enquiries if (s := secs(e.created_at, e.rough_at)) is not None]
    precise = [s for e in enquiries if (s := secs(e.created_at, e.precise_at)) is not None]
    quotes = session.scalars(select(Quote)).all()
    items = [i for q in quotes for i in q.draft.get("items", [])]
    lines = sum(len(q.draft.get("lines", [])) for q in quotes)
    overrides = session.scalars(select(PriceOverride)).all()
    price_edits = [o for o in overrides if o.field in ("unit_price", "qty", "removed")]
    per_template: dict[str, int] = {}
    for o in price_edits:
        per_template[o.template_id or "manual"] = per_template.get(o.template_id or "manual", 0) + 1
    changes = session.scalars(select(ChangeRow)).all()
    approved = [c for c in changes if c.gate == Gate.CLIENT_APPROVED.value]
    billed = sum(
        (D(ln["total"]) for c in approved for ln in c.data["lines"] if D(ln["total"]) > 0), D(0)
    )
    included = sum(1 for c in changes if c.data["scope"] == "INCLUDED")
    declined = [e for e in enquiries if e.screening.get("outcome") == "SUGGEST_DECLINE"]
    bench = session.scalars(select(BenchmarkEntry)).all()
    inputs = load_config()["inputs"]
    hours_saved = founder_hours_saved_per_week(
        [D(b.manual_minutes) for b in bench],
        [D(b.livequote_minutes) for b in bench],
        D(load_config()["scenarios"]["s1"]["small_quotes_per_year"]),
    )
    events = session.scalars(
        select(Event).where(Event.kind.in_(("customer_viewed", "customer_accepted")))
    ).all()
    variants: dict[str, dict[str, int]] = {}
    for ev in events:
        v = str(ev.payload.get("variant", "itemised"))
        variants.setdefault(v, {"views": 0, "accepted": 0})
        variants[v]["views" if ev.kind == "customer_viewed" else "accepted"] += 1
    return {
        "median_seconds_to_rough": _median_secs(rough),
        "rough_samples": len(rough),
        "median_seconds_to_precise": _median_secs(precise),
        "precise_samples": len(precise),
        "green_rate": str(
            (D(sum(1 for i in items if i["item_class"] == "GREEN")) / D(len(items))).quantize(
                D("0.001")
            )
        )
        if items
        else None,
        "items_classified": len(items),
        "override_rate": str((D(len(price_edits)) / D(lines)).quantize(D("0.001")))
        if lines
        else None,
        "overrides_by_template": per_template,
        "change_value_billed": str(billed),
        "included_items": included,
        "enquiries_screened_out": len(declined),
        "hours_not_spent": str(D(len(declined)) * D(inputs["hours_per_manual_quote"]["value"])),
        "founder_hours_saved_per_week": str(hours_saved) if hours_saved is not None else None,
        "benchmark_entries": len(bench),
        "acceptance_by_variant": variants,
    }


def home_view(session: Session) -> dict[str, Any]:
    m = measured(session)
    enquiries = session.scalars(select(Enquiry)).all()
    pipeline = {s: sum(1 for e in enquiries if e.status == s) for s in PIPELINE}
    attention: list[dict[str, str]] = []
    for q in session.scalars(select(Quote).where(Quote.status == "draft")).all():
        open_items = [
            i
            for i in q.draft.get("items", [])
            if i["item_class"] == "YELLOW" and i["item_ref"] not in q.draft.get("resolved", {})
        ]
        if open_items:
            attention.append(
                {
                    "kind": "yellow",
                    "text": f"{q.id}: {len(open_items)} items open",
                    "href": f"/quotes/{q.id}",
                }
            )
    for c in session.scalars(select(ChangeRow).where(ChangeRow.gate == "INTERNAL_APPROVED")):
        attention.append(
            {
                "kind": "approval",
                "text": f"{c.id} waits for client approval",
                "href": f"/site/{c.project_id}",
            }
        )
    approved_f = {
        ev.payload.get("draft_event")
        for ev in session.scalars(select(Event).where(Event.kind == "followup_approved"))
    }
    for ev in session.scalars(select(Event).where(Event.kind == "followup_drafted")):
        if ev.id not in approved_f and ev.payload.get("due", "9999") <= today().isoformat():
            attention.append(
                {
                    "kind": "followup",
                    "text": f"{ev.entity_id}: {ev.payload.get('label')} due",
                    "href": f"/quotes/{ev.entity_id}",
                }
            )
    stale = [
        mm
        for mm in materials(session).values()
        if mm.age_days(today()) > build_ctx(session).policy.price_freshness_days
    ]
    if stale:
        attention.append(
            {
                "kind": "stale",
                "text": f"{len(stale)} material prices older than 180 days",
                "href": "/materials?stale=1",
            }
        )
    from app.domain.projects import project_view

    for p in session.scalars(select(ProjectRow)).all():
        if project_view(session, p.id)["in_revision_review"]:
            attention.append(
                {"kind": "review", "text": f"{p.name}: revision review", "href": f"/site/{p.id}"}
            )
    for e in enquiries:
        if e.screening and not e.screening.get("decided"):
            attention.append(
                {
                    "kind": "screening",
                    "text": f"{e.title}: screening "
                    f"{e.screening['outcome'].replace('_', ' ').lower()}",
                    "href": f"/enquiries/{e.id}",
                }
            )
    results = {r.key: r for r in run_scenarios(load_config())}
    return {
        "kpis": {
            "seconds_to_rough": m["median_seconds_to_rough"],
            "seconds_to_precise": m["median_seconds_to_precise"],
            "hours_saved_per_week": m["founder_hours_saved_per_week"],
            "change_revenue_secured": m["change_value_billed"],
        },
        "roi": {
            "baseline_profit": str(results["baseline"].net_profit),
            "s1_profit": str(results["s1"].net_profit),
            "uplift": str(results["s1"].net_profit - results["baseline"].net_profit),
            "assumptions": [
                f"{k.replace('_', ' ')}: {v['value']} [{v['tag']}]"
                for k, v in load_config()["inputs"].items()
            ],
        },
        "attention": attention,
        "pipeline": pipeline,
    }


def impact_view(session: Session, overrides: dict[str, str] | None = None) -> dict[str, Any]:
    config = load_config()
    results = run_scenarios(config, overrides)
    mc = monte_carlo(config)
    be = break_even(config)
    return {
        "inputs": config["inputs"],
        "scenarios": [
            {
                "key": r.key,
                "label": r.label,
                "revenue": str(r.revenue),
                "gross_profit": str(r.gross_profit),
                "leak_cost": str(r.leak_cost),
                "overhead": str(r.overhead),
                "subscription": str(r.subscription),
                "project_lead": str(r.project_lead),
                "net_profit": str(r.net_profit),
                "gross_margin": str(r.gross_margin),
                "margin_after_leak": str(r.margin_after_leak),
                "net_margin": str(r.net_margin),
                "steps": list(r.steps),
            }
            for r in results
        ],
        "deck_targets": config["deck_targets"],
        "tornado": [
            {"name": b.name, "low": str(b.low), "high": str(b.high), "swing": str(b.swing)}
            for b in tornado(config)
        ],
        "monte_carlo": {
            "runs": mc.runs,
            "seed": mc.seed,
            "profit": [str(x) for x in mc.profit],
            "margin": [str(x) for x in mc.margin],
            "scenario": config["monte_carlo"]["scenario"],
            "distributions": config["monte_carlo"]["triangular"],
        },
        "break_even": {
            "subscription_hours_per_year": str(be.subscription_hours_per_year),
            "lead_extra_revenue": str(be.lead_extra_revenue),
            "lead_gate_margin": str(be.lead_gate_margin),
            "lead_gate_open": be.lead_gate_open,
        },
        "measured": measured(session),
    }


def _read_json(name: str) -> Any:
    path = REPORTS_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def traceability() -> list[dict[str, str]]:
    text = (REPO_ROOT / "docs" / "TRACEABILITY.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        header = cells[0] == "ShopfitCo problem or claim"
        if len(cells) == 4 and not set(cells[0]) <= {"-"} and not header:
            rows.append(
                {"problem": cells[0], "feature": cells[1], "tests": cells[2], "metric": cells[3]}
            )
    return rows


def proof_view(session: Session) -> dict[str, Any]:
    pytest_report = _read_json("pytest.json")
    tests = []
    summary: dict[str, Any] = {}
    if pytest_report:
        summary = pytest_report.get("summary", {})
        for t in pytest_report.get("tests", []):
            tests.append(
                {
                    "name": t["nodeid"],
                    "outcome": t["outcome"],
                    "duration": round(t.get("call", {}).get("duration", 0.0), 3),
                }
            )
    guards = session.scalars(
        select(Event).where(Event.entity == "guard").order_by(Event.id.desc())
    ).all()
    screening = session.scalars(select(Event).where(Event.kind == "screening")).all()
    counts: dict[str, int] = {}
    for g in guards:
        counts[g.kind] = counts.get(g.kind, 0) + int(g.payload.get("count", 1))
    counts["screening_rule_fired"] = len(screening)
    return {
        "tests": {
            "summary": summary,
            "created": pytest_report.get("created") if pytest_report else None,
            "commit": _commit(),
            "items": tests,
        },
        "eval": _read_json("eval.json"),
        "backtest": _read_json("backtest.json"),
        "guard_counts": counts,
        "guard_labels": {**GUARD_KINDS, "screening_rule_fired": "Screening rule fired"},
        "guard_log": [
            {
                "kind": g.kind,
                "label": GUARD_KINDS.get(g.kind, g.kind),
                "entity_id": g.entity_id,
                "payload": g.payload,
                "at": g.at.isoformat(),
            }
            for g in guards[:100]
        ],
        "traceability": traceability(),
        "not_yet": NOT_YET,
    }


def _commit() -> str | None:
    head = REPO_ROOT / ".git" / "HEAD"
    if not head.exists():
        return None
    ref = head.read_text(encoding="utf-8").strip()
    if ref.startswith("ref: "):
        path = REPO_ROOT / ".git" / ref[5:]
        if path.exists():
            return path.read_text(encoding="utf-8").strip()[:8]
        packed = REPO_ROOT / ".git" / "packed-refs"
        if packed.exists():
            m = re.search(rf"^([0-9a-f]+) {re.escape(ref[5:])}$", packed.read_text(), re.M)
            return m.group(1)[:8] if m else None
        return None
    return ref[:8]


NOT_YET = [
    "Not legal advice: whether a change is billable depends on the contract (VOB/B or BGB).",
    "Prices are only as good as the firm's own quotes and supplier lists; no live market scraping.",
    "Custom and complex jobs may still need a site visit; LiveQuote speeds up, it does not "
    "replace, the owner's judgment.",
    "It cannot force a client to approve a change.",
    "The capacity planner is a simplified critical-chain model, not a full scheduling system.",
    "Demo data is fictional or indicative; ROI and scenario figures are assumptions [A] until "
    "measured with ShopfitCo's real data.",
]


def add_benchmark(session: Session, data: dict[str, Any], user: str) -> BenchmarkEntry:
    manual, tool = D(str(data["manual_minutes"])), D(str(data["livequote_minutes"]))
    if manual <= 0 or tool <= 0:
        raise ValueError("Minutes must be positive")
    entry = BenchmarkEntry(
        label=str(data["label"])[:200],
        manual_minutes=str(manual),
        livequote_minutes=str(tool),
        deviation_pct=str(D(str(data.get("deviation_pct", "0")))),
        corrections=int(data.get("corrections", 0)),
        recorded_by=user,
    )
    session.add(entry)
    session.flush()
    return entry


def benchmark_list(session: Session) -> list[dict[str, Any]]:
    return [
        {
            "id": b.id,
            "label": b.label,
            "manual_minutes": b.manual_minutes,
            "livequote_minutes": b.livequote_minutes,
            "deviation_pct": b.deviation_pct,
            "corrections": b.corrections,
            "recorded_by": b.recorded_by,
            "at": b.at.isoformat(),
        }
        for b in session.scalars(select(BenchmarkEntry).order_by(BenchmarkEntry.id))
    ]
