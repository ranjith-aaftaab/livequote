"""Schema. History tables are append-only, enforced by triggers in the database itself.

SQLite is the default (one firm, one file on a persistent volume). PostgreSQL has equivalent
triggers (see install_triggers) but is untested here (decision 21).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    Connection,
    DateTime,
    Engine,
    ForeignKey,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSON, list[Any]: JSON}


class Enquiry(Base):
    __tablename__ = "enquiries"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    channel: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    customer_name: Mapped[str] = mapped_column(String, default="")
    postcode: Mapped[str] = mapped_column(String, default="")
    project_type: Mapped[str] = mapped_column(String, default="retail")
    requested_start: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="new")
    extraction: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    screening: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rough: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rough_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    precise_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Quote(Base):
    """Mutable header and working draft. Frozen content lives in quote_versions."""

    __tablename__ = "quotes"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    enquiry_id: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="draft")
    public_token: Mapped[str] = mapped_column(String, unique=True)
    draft: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    variant: Mapped[str] = mapped_column(String, default="itemised")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class QuoteVersion(Base):
    __tablename__ = "quote_versions"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    quote_id: Mapped[str] = mapped_column(String)
    version: Mapped[int]
    lines: Mapped[list[Any]] = mapped_column(JSON)
    net: Mapped[str] = mapped_column(String)
    frozen_by: Mapped[str] = mapped_column(String)
    note: Mapped[str] = mapped_column(String, default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PriceOverride(Base):
    __tablename__ = "price_overrides"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    quote_id: Mapped[str] = mapped_column(String)
    line_id: Mapped[str] = mapped_column(String)
    template_id: Mapped[str] = mapped_column(String, default="")
    field: Mapped[str] = mapped_column(String)
    original: Mapped[str] = mapped_column(String)
    new: Mapped[str] = mapped_column(String)
    user: Mapped[str] = mapped_column(String)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    """Approvals, sends, acceptances, screening decisions, guardrail hits."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    entity: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    user: Mapped[str] = mapped_column(String)
    # v3: who exactly acted. Null for system, seed and customer events.
    user_id: Mapped[str | None] = mapped_column(String, nullable=True)
    role: Mapped[str | None] = mapped_column(String, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MaterialRow(Base):
    __tablename__ = "materials"
    material_id: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class MaterialPriceChange(Base):
    __tablename__ = "material_price_history"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    material_id: Mapped[str] = mapped_column(String)
    old: Mapped[str] = mapped_column(String)
    new: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)
    user: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LabourRow(Base):
    __tablename__ = "labour_rates"
    rate_id: Mapped[str] = mapped_column(String, primary_key=True)
    role: Mapped[str] = mapped_column(String)
    rate: Mapped[str] = mapped_column(String)


class SettingsRow(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class SettingsHistory(Base):
    __tablename__ = "settings_history"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    user: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProjectRow(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    quote_id: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)
    baseline: Mapped[list[Any]] = mapped_column(JSON)
    acknowledged_ratio: Mapped[str] = mapped_column(String, default="0")
    review_pending: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JournalEntry(Base):
    __tablename__ = "journal"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    audio_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    author: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChangeRow(Base):
    __tablename__ = "change_items"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(String)
    journal_id: Mapped[int | None] = mapped_column(nullable=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    gate: Mapped[str] = mapped_column(String, default="BLOCKED")
    public_token: Mapped[str] = mapped_column(String, unique=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(String)
    number: Mapped[str] = mapped_column(String)
    lines: Mapped[list[Any]] = mapped_column(JSON)
    no_charge: Mapped[list[Any]] = mapped_column(JSON, default=list)
    deposit: Mapped[str] = mapped_column(String, default="0.00")
    deviation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_period: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BenchmarkEntry(Base):
    __tablename__ = "benchmark"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String)
    manual_minutes: Mapped[str] = mapped_column(String)
    livequote_minutes: Mapped[str] = mapped_column(String)
    deviation_pct: Mapped[str] = mapped_column(String)
    corrections: Mapped[int]
    recorded_by: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    """A person who can sign in. Roles: owner, manager, supervisor, viewer."""

    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True)
    name: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    password_hash: Mapped[str] = mapped_column(String)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(Base):
    """Server-side session. Only the SHA-256 of the cookie value is stored."""

    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    csrf: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)


class PublicLink(Base):
    """Expiry and revocation for customer links (quote and change tokens)."""

    __tablename__ = "public_links"
    token: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String)  # quote | change
    entity_id: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


APPEND_ONLY = (
    "quote_versions",
    "price_overrides",
    "events",
    "material_price_history",
    "settings_history",
    "journal",
    "benchmark",
)


PG_FUNCTION = """
CREATE OR REPLACE FUNCTION livequote_append_only() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END;
$$ LANGUAGE plpgsql
"""


def install_triggers(conn: Connection) -> None:
    """Append-only guard for history tables. Idempotent; also run by Alembic (env.py)."""
    if conn.dialect.name == "postgresql":  # pragma: no cover - no PostgreSQL in CI
        conn.execute(text(PG_FUNCTION))
        for table in APPEND_ONLY:
            conn.execute(text(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                    "FOR EACH ROW EXECUTE FUNCTION livequote_append_only()"
                )
            )
        return
    for table in APPEND_ONLY:
        for op in ("UPDATE", "DELETE"):
            conn.execute(
                text(
                    f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} "
                    f"BEFORE {op} ON {table} "
                    f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"
                )
            )


def _install_triggers(engine: Engine) -> None:
    with engine.begin() as conn:
        install_triggers(conn)


def make_engine(url: str = "sqlite://", *, migrate: bool | None = None) -> Engine:
    """In-memory databases (tests) use create_all; file and server databases run Alembic."""
    kwargs: dict[str, Any] = {}
    sqlite = url.startswith("sqlite")
    if sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    if url == "sqlite://":
        from sqlalchemy.pool import StaticPool

        kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)

    if sqlite:

        @event.listens_for(engine, "connect")
        def _fk(dbapi_conn: Any, _record: object) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    if migrate is None:
        migrate = url != "sqlite://"
    if migrate:
        from app.db.migrate import upgrade_head

        upgrade_head(engine)
    else:
        Base.metadata.create_all(engine)
    _install_triggers(engine)
    return engine


def drop_all(engine: Engine) -> None:
    """Demo reset only: drops and recreates every business table, including history.

    Accounts and sessions survive, otherwise a reset would lock the owner out.
    """
    keep = {"users", "auth_sessions"}
    tables = [t for t in Base.metadata.sorted_tables if t.name not in keep]
    Base.metadata.drop_all(engine, tables=tables)
    Base.metadata.create_all(engine)
    _install_triggers(engine)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def record_event(
    session: Session,
    entity: str,
    entity_id: str,
    kind: str,
    *,
    user: str,
    payload: dict[str, Any] | None = None,
) -> Event:
    user_id: str | None = None
    role: str | None = None
    if user.startswith("U-"):
        # v3: callers pass the signed-in user's id; store id, role and the readable name.
        account = session.get(User, user)
        if account is not None:
            user_id, role, user = account.id, account.role, account.name
    ev = Event(
        entity=entity,
        entity_id=entity_id,
        kind=kind,
        user=user,
        user_id=user_id,
        role=role,
        payload=payload or {},
    )
    session.add(ev)
    session.flush()
    return ev


def display_name(session: Session, value: str) -> str:
    """History rows store a user id (U-0001); audit views show the person's name."""
    if value.startswith("U-"):
        account = session.get(User, value)
        if account is not None:
            return account.name
    return value
