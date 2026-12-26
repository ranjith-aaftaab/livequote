"""Users, sessions, first-run setup and demo accounts."""

import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.passwords import DUMMY_HASH, check_strength, hash_password, verify_password
from app.db.models import AuthSession, User, record_event

log = logging.getLogger("livequote.auth")

ROLES = ("viewer", "supervisor", "manager", "owner")
RANK = {r: i for i, r in enumerate(ROLES)}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEMO_ACCOUNTS = (
    ("owner@demo.livequote.app", "Demo Owner", "owner"),
    ("manager@demo.livequote.app", "Demo Manager", "manager"),
    ("supervisor@demo.livequote.app", "Demo Supervisor", "supervisor"),
    ("viewer@demo.livequote.app", "Demo Viewer", "viewer"),
)


class AuthError(Exception):
    """Wrong credentials or an invalid setup token. Message is safe to show."""


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def normalise_email(email: str) -> str:
    e = email.strip().lower()
    if not EMAIL.match(e):
        raise ValueError("Enter a valid e-mail address.")
    return e


def user_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User)) or 0


def _next_id(session: Session) -> str:
    return f"U-{user_count(session) + 1:04d}"


def create_user(
    session: Session, email: str, name: str, role: str, password: str, *, by: str = "system"
) -> User:
    if role not in RANK:
        raise ValueError(f"Unknown role {role}.")
    if not name.strip():
        raise ValueError("Enter a name.")
    e = normalise_email(email)
    if session.scalar(select(User).where(User.email == e)) is not None:
        raise ValueError("A user with this e-mail already exists.")
    check_strength(password)
    user = User(
        id=_next_id(session),
        email=e,
        name=name.strip(),
        role=role,
        password_hash=hash_password(password),
    )
    session.add(user)
    session.flush()
    record_event(session, "user", user.id, "user_created", user=by, payload={"role": role})
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    try:
        e = normalise_email(email)
    except ValueError:
        e = ""
    user = session.scalar(select(User).where(User.email == e)) if e else None
    if user is None or not user.active:
        verify_password(DUMMY_HASH, password)  # same cost either way
        raise AuthError("E-mail or password is not correct.")
    if not verify_password(user.password_hash, password):
        raise AuthError("E-mail or password is not correct.")
    user.last_login_at = _now()
    return user


@dataclass(frozen=True)
class IssuedSession:
    raw: str
    csrf: str
    expires_at: datetime


def issue_session(session: Session, user: User, ttl_hours: int) -> IssuedSession:
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    expires = _now() + timedelta(hours=ttl_hours)
    session.add(AuthSession(id=token_hash(raw), user_id=user.id, csrf=csrf, expires_at=expires))
    session.flush()
    return IssuedSession(raw, csrf, expires)


def resolve_session(session: Session, raw: str) -> tuple[AuthSession, User] | None:
    row = session.get(AuthSession, token_hash(raw))
    if row is None or row.revoked or _aware(row.expires_at) <= _now():
        return None
    user = session.get(User, row.user_id)
    if user is None or not user.active:
        return None
    return row, user


def revoke_session(session: Session, raw: str) -> None:
    row = session.get(AuthSession, token_hash(raw))
    if row is not None:
        row.revoked = True


def revoke_all_for(session: Session, user_id: str) -> None:
    for row in session.scalars(select(AuthSession).where(AuthSession.user_id == user_id)):
        row.revoked = True


# First-run setup --------------------------------------------------------------------------

_SETUP_HASH: str | None = None


def ensure_setup_token(session: Session) -> str | None:
    """When no user exists, create a one-time token and print it to the server log."""
    global _SETUP_HASH  # noqa: PLW0603 - process-wide one-time secret
    if user_count(session) > 0:
        _SETUP_HASH = None
        return None
    raw = secrets.token_urlsafe(24)
    _SETUP_HASH = token_hash(raw)
    log.warning(
        "No user exists yet. Open /setup in the app and use this one-time setup token: %s", raw
    )
    return raw


def setup_needed(session: Session) -> bool:
    return user_count(session) == 0


def complete_setup(session: Session, token: str, email: str, name: str, password: str) -> User:
    global _SETUP_HASH  # noqa: PLW0603
    if user_count(session) > 0 or _SETUP_HASH is None:
        raise AuthError("Setup is already complete.")
    if not hmac.compare_digest(_SETUP_HASH, token_hash(token.strip())):
        raise AuthError("The setup token is not correct. Copy it from the server log.")
    user = create_user(session, email, name, "owner", password, by="setup")
    _SETUP_HASH = None
    return user


def ensure_demo_users(session: Session, password: str) -> None:
    """Demo workspaces only: one account per role, all with DEMO_PASSWORD."""
    for email, name, role in DEMO_ACCOUNTS:
        if session.scalar(select(User).where(User.email == email)) is None:
            create_user(session, email, name, role, password, by="seed")
