"""v3 security tests (section 3). IDs T39-T45 are assigned in docs/UPGRADE_CHECKLIST.md."""

import io
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.api import main
from app.api.deps import get_engine
from app.auth.deps import CSRF_COOKIE, SESSION_COOKIE
from app.db.models import Event, PublicLink, Quote, session_scope
from app.security.ratelimit import LOGIN, LOGIN_IP, PUBLIC_TOKEN
from app.security.uploads import UploadRejectedError, check_upload
from tests.conftest import DEMO_PASSWORD, login_as

app = main.app
PUBLIC_ALLOW_LIST = {
    ("GET", "/health"),
    ("GET", "/auth/setup-status"),
    ("POST", "/auth/setup"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
    ("GET", "/public/quote/{tok}"),
    ("POST", "/public/quote/{tok}/accept"),
    ("GET", "/public/change/{tok}"),
    ("POST", "/public/change/{tok}/approve"),
    ("POST", "/public/change/{tok}/question"),
}


def _auth_roles(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dep: Any) -> None:
        role = getattr(dep.call, "__lq_auth__", None)
        if role:
            found.add(role)
        for sub in dep.dependencies:
            walk(sub)

    walk(route.dependant)
    return found


def _api_routes() -> list[tuple[str, str, APIRoute]]:
    out = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            out.extend((m, r.path, r) for m in sorted(r.methods))
    return out


@pytest.fixture(autouse=True)
def _clean_limits() -> None:
    LOGIN.reset()
    LOGIN_IP.reset()
    PUBLIC_TOKEN.reset()


def fresh() -> TestClient:
    return TestClient(app)


def test_t39_every_route_needs_auth_or_is_allow_listed() -> None:
    missing = [
        (m, p)
        for m, p, r in _api_routes()
        if not _auth_roles(r) and (m, p) not in PUBLIC_ALLOW_LIST
    ]
    assert missing == []
    registered = {(m, p) for m, p, _ in _api_routes()}
    assert registered >= PUBLIC_ALLOW_LIST  # no stale allow-list entries


def test_t40_anonymous_calls_get_401_everywhere_except_allow_list() -> None:
    c = fresh()
    for method, path, _ in _api_routes():
        if (method, path) in PUBLIC_ALLOW_LIST:
            continue
        url = re.sub(r"\{[^}]+\}", "X-1", path)
        r = c.request(method, url, json={})
        assert r.status_code == 401, (method, path, r.status_code)


@pytest.mark.parametrize(
    ("role", "method", "url", "body", "allowed"),
    [
        ("viewer", "GET", "/quotes", None, True),
        ("viewer", "POST", "/enquiries", {"title": "x", "channel": "text"}, False),
        ("viewer", "PATCH", "/settings", {"settings": {}}, False),
        ("supervisor", "POST", "/enquiries", {"title": "x", "channel": "text"}, False),
        ("manager", "POST", "/enquiries", {"title": "x", "channel": "text"}, True),
        ("manager", "POST", "/quotes/Q-001/approve", None, False),
        ("manager", "PATCH", "/settings", {"settings": {}}, False),
        ("manager", "GET", "/users", None, False),
        ("manager", "POST", "/demo/reset", None, False),
        ("owner", "GET", "/users", None, True),
        ("owner", "GET", "/admin/health", None, True),
        ("manager", "GET", "/admin/health", None, False),
    ],
)
def test_t41_role_matrix(
    role: str, method: str, url: str, body: dict[str, Any] | None, allowed: bool
) -> None:
    c = login_as(fresh(), role)
    r = c.request(method, url, json=body)
    if allowed:
        assert r.status_code not in (401, 403), r.text
    else:
        assert r.status_code == 403, (r.status_code, r.text)


def test_t42_state_changes_need_the_csrf_header() -> None:
    c = login_as(fresh(), "manager")
    good = c.headers.pop("X-CSRF-Token")
    body = {"title": "csrf", "channel": "text"}
    assert c.post("/enquiries", json=body).status_code == 403
    assert c.post("/enquiries", json=body, headers={"X-CSRF-Token": "x"}).status_code == 403
    assert c.post("/enquiries", json=body, headers={"X-CSRF-Token": good}).status_code == 200
    assert c.get("/quotes").status_code == 200  # safe methods need no header


def test_t43_login_cookies_throttle_and_no_enumeration() -> None:
    c = fresh()
    r = c.post("/auth/login", json={"email": "owner@demo.livequote.app", "password": DEMO_PASSWORD})
    assert r.status_code == 200
    cookie_headers = r.headers.get_list("set-cookie")
    session_cookie = next(h for h in cookie_headers if h.startswith(SESSION_COOKIE + "="))
    assert "HttpOnly" in session_cookie and "SameSite=lax" in session_cookie
    assert any(h.startswith(CSRF_COOKIE + "=") and "HttpOnly" not in h for h in cookie_headers)
    wrong = c.post("/auth/login", json={"email": "owner@demo.livequote.app", "password": "nope"})
    unknown = c.post("/auth/login", json={"email": "nobody@demo.livequote.app", "password": "no"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no user enumeration
    for _ in range(5):
        c.post("/auth/login", json={"email": "viewer@demo.livequote.app", "password": "bad"})
    locked = c.post(
        "/auth/login", json={"email": "viewer@demo.livequote.app", "password": DEMO_PASSWORD}
    )
    assert locked.status_code == 429  # even the right password waits out the lockout
    LOGIN.reset()
    c = login_as(fresh(), "viewer")
    assert c.get("/auth/me").json()["role"] == "viewer"
    assert c.post("/auth/logout").status_code == 200
    assert c.get("/auth/me").status_code == 401  # logout revoked the server-side session


def _sent_quote_token() -> tuple[str, str]:
    with session_scope(get_engine()) as s:
        q = s.scalars(select(Quote).where(Quote.status == "sent")).first()
        assert q is not None
        return q.id, q.public_token


def test_t44_public_links_expire_revoke_rate_limit_and_log_access() -> None:
    owner = login_as(fresh(), "owner")
    assert owner.post("/demo/reset").status_code == 200
    qid, tok = _sent_quote_token()
    anon = fresh()
    r = anon.get(f"/public/quote/{tok}")
    assert r.status_code == 200
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    with session_scope(get_engine()) as s:
        ev = s.scalars(select(Event).where(Event.kind == "link_viewed")).all()[-1]
        assert set(ev.payload) == {"ip_hash", "user_agent"} and len(ev.payload["ip_hash"]) == 16
        link = s.get(PublicLink, tok)
        assert link is not None
        link.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    assert anon.get(f"/public/quote/{tok}").status_code == 404
    with session_scope(get_engine()) as s:
        link = s.get(PublicLink, tok)
        assert link is not None
        link.expires_at = datetime.now(UTC) + timedelta(days=5)
    assert anon.get(f"/public/quote/{tok}").status_code == 200
    assert owner.post(f"/quotes/{qid}/link/revoke").json()["revoked_at"] is not None
    assert anon.get(f"/public/quote/{tok}").status_code == 404
    new_tok = owner.post(f"/quotes/{qid}/link/reissue").json()["token"]
    assert new_tok != tok and anon.get(f"/public/quote/{new_tok}").status_code == 200
    PUBLIC_TOKEN.reset()
    codes = [anon.get(f"/public/quote/{new_tok}").status_code for _ in range(61)]
    assert codes[-1] == 429
    assert anon.get("/public/quote/not-a-token").status_code in (404, 429)


def test_t45_hardening_headers_health_and_demo_reset_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    anon = fresh()
    r = anon.get("/health")
    assert r.json() == {"ok": True}
    for h in (
        "x-content-type-options",
        "referrer-policy",
        "content-security-policy",
        "x-request-id",
    ):
        assert h in r.headers
    too_big = anon.post(
        "/auth/login", content=b"x" * 2_000_001, headers={"content-type": "application/json"}
    )
    assert too_big.status_code == 413
    owner = login_as(fresh(), "owner")
    monkeypatch.setattr(
        main, "SETTINGS", main.SETTINGS.model_copy(update={"app_env": "production"})
    )
    assert owner.post("/demo/reset").status_code == 404


def test_price_history_shows_the_person_not_a_role_string() -> None:
    owner = login_as(fresh(), "owner")
    owner.post("/demo/reset")
    r = owner.patch(
        "/materials/SW-OAK-GP-27", json={"price_net": "118.00", "source": "supplier list"}
    )
    assert r.status_code == 200
    assert owner.get("/materials/SW-OAK-GP-27/history").json()[-1]["user"] == "Demo Owner"


def _jpeg_with_gps() -> bytes:
    img = Image.new("RGB", (8, 8), "white")
    exif = Image.Exif()
    exif[0x8825] = {2: (49.0, 27.0, 0.0)}  # GPSInfo: latitude
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_uploads_type_size_and_exif_stripping() -> None:
    raw = _jpeg_with_gps()
    assert Image.open(io.BytesIO(raw)).getexif()
    clean = check_upload("image", "site.jpg", "image/jpeg", raw).data
    assert not Image.open(io.BytesIO(clean)).getexif()
    with pytest.raises(UploadRejectedError):
        check_upload("image", "site.jpg", "image/jpeg", b"%PDF-1.7 pretending")
    with pytest.raises(UploadRejectedError):
        check_upload("pdf", "plan.exe", "application/pdf", b"%PDF-1.7")
    with pytest.raises(UploadRejectedError):
        check_upload("audio", "note.webm", "audio/webm", b"\x1a\x45\xdf\xa3" + b"0" * 26_000_000)
    with pytest.raises(UploadRejectedError):
        check_upload("transcript", "call.vtt", "text/vtt", b"\x00\x01binary")
    assert check_upload("transcript", "call.vtt", "text/vtt", b"WEBVTT\n\nhello").data


def test_transcribe_rejects_wrong_audio() -> None:
    c = login_as(fresh(), "supervisor")
    r = c.post(
        "/enquiries/E-001/transcribe",
        files={"audio": ("note.webm", b"not audio at all", "audio/webm")},
    )
    assert r.status_code == 415
