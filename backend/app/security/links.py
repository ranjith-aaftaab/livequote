"""Customer link lifecycle: expiry, revocation, rate limit and access events (v3 section 3.3).

Tokens stay secrets.token_urlsafe values on the quote and change rows. This table adds the
lifecycle. A link row is created the first time a token is used or shown to staff.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ChangeRow, Event, PublicLink, Quote, record_event
from app.domain.state import settings as firm_settings
from app.security.ratelimit import PUBLIC_TOKEN

GRACE_DAYS = 30


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def ip_hash(ip: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()[:16]


def _validity_days(session: Session) -> int:
    return int(firm_settings(session).get("quote_validity_days", 30))


def _start(session: Session, kind: str, entity_id: str, fallback: datetime) -> datetime:
    if kind == "quote":
        sent = session.scalar(
            select(Event.at).where(
                Event.entity == "quote", Event.entity_id == entity_id, Event.kind == "sent"
            )
        )
        if sent is not None:
            return _aware(sent)
    return _aware(fallback)


def ensure_link(session: Session, kind: str, token: str) -> PublicLink | None:
    link = session.get(PublicLink, token)
    if link is not None:
        return link
    if kind == "quote":
        quote = session.scalar(select(Quote).where(Quote.public_token == token))
        if quote is None:
            return None
        entity_id, created = quote.id, quote.created_at
    else:
        change = session.scalar(select(ChangeRow).where(ChangeRow.public_token == token))
        if change is None:
            return None
        entity_id, created = change.id, change.at
    days = _validity_days(session) + GRACE_DAYS
    link = PublicLink(
        token=token,
        kind=kind,
        entity_id=entity_id,
        expires_at=_start(session, kind, entity_id, created) + timedelta(days=days),
    )
    session.add(link)
    session.flush()
    return link


def check_public(session: Session, request: Request, kind: str, token: str, action: str) -> None:
    """Gate for every public route. Unknown, expired and revoked links look the same."""
    if not PUBLIC_TOKEN.allow(f"{kind}:{token}"):
        raise HTTPException(429, "Too many requests for this link. Please wait a minute.")
    link = ensure_link(session, kind, token)
    now = datetime.now(UTC)
    if link is None or link.revoked_at is not None or _aware(link.expires_at) <= now:
        raise HTTPException(404, "This link is not valid any more. Please contact ShopfitCo.")
    record_event(
        session,
        kind,
        link.entity_id,
        f"link_{action}",
        user="customer",
        payload={
            "ip_hash": ip_hash(client_ip(request)),
            "user_agent": request.headers.get("user-agent", "")[:200],
        },
    )


def revoke(session: Session, kind: str, entity_id: str, by: str) -> None:
    token = _token_of(session, kind, entity_id)
    link = ensure_link(session, kind, token)
    if link is not None and link.revoked_at is None:
        link.revoked_at = datetime.now(UTC)
        link.revoked_by = by
        record_event(session, kind, entity_id, "link_revoked", user=by)


def reissue(session: Session, kind: str, entity_id: str, by: str) -> str:
    """Revoke the old link and give the entity a fresh token with a fresh expiry."""
    revoke(session, kind, entity_id, by)
    token = secrets.token_urlsafe(16)
    row = session.get(Quote, entity_id) if kind == "quote" else session.get(ChangeRow, entity_id)
    if row is None:
        raise HTTPException(404, "Not found")
    row.public_token = token
    session.flush()
    link = PublicLink(
        token=token,
        kind=kind,
        entity_id=entity_id,
        expires_at=datetime.now(UTC) + timedelta(days=_validity_days(session) + GRACE_DAYS),
    )
    session.add(link)
    record_event(session, kind, entity_id, "link_reissued", user=by)
    session.flush()
    return token


def link_status(session: Session, kind: str, entity_id: str) -> dict[str, str | None]:
    token = _token_of(session, kind, entity_id)
    link = ensure_link(session, kind, token)
    if link is None:
        return {"expires_at": None, "revoked_at": None}
    return {
        "expires_at": _aware(link.expires_at).isoformat(),
        "revoked_at": _aware(link.revoked_at).isoformat() if link.revoked_at else None,
    }


def _token_of(session: Session, kind: str, entity_id: str) -> str:
    row = session.get(Quote, entity_id) if kind == "quote" else session.get(ChangeRow, entity_id)
    if row is None:
        raise HTTPException(404, "Not found")
    return row.public_token
