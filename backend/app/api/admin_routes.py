"""Owner administration: users, detailed health, customer links, starter catalogue, DSGVO."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.auth_routes import user_view
from app.api.deps import DB
from app.auth.deps import Manager, Owner
from app.auth.passwords import check_strength, hash_password
from app.auth.service import RANK, create_user, revoke_all_for
from app.config import get_settings
from app.db.models import MaterialRow, User, record_event
from app.domain import privacy
from app.domain.state import seed_reference_data
from app.paths import demo_mode
from app.security import links
from app.stt.whisper import recorded_notes

router = APIRouter(tags=["admin"])


class UserIn(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(min_length=1, max_length=120)
    role: str
    password: str = Field(max_length=200)


class UserPatch(BaseModel):
    role: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, max_length=200)


class CustomerIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=200)


@router.get("/admin/health")
def admin_health(_owner: Owner, session: DB) -> dict[str, Any]:
    s = get_settings()
    return {
        "ok": True,
        "app_env": s.app_env,
        "demo_mode": demo_mode(),
        "recorded_notes": recorded_notes(),
        "llm": "gemini" if s.gemini_api_key else ("anthropic" if s.anthropic_api_key else "rules"),
        "database": session.get_bind().dialect.name,
        "materials": session.scalar(select(func.count()).select_from(MaterialRow)) or 0,
        "users": session.scalar(select(func.count()).select_from(User)) or 0,
    }


@router.get("/users")
def list_users(_owner: Owner, session: DB) -> list[dict[str, Any]]:
    return [
        {
            **user_view(u),
            "active": u.active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in session.scalars(select(User).order_by(User.id))
    ]


@router.post("/users")
def add_user(owner: Owner, body: UserIn, session: DB) -> dict[str, Any]:
    user = create_user(session, body.email, body.name, body.role, body.password, by=owner.id)
    return user_view(user)


@router.patch("/users/{uid}")
def patch_user(owner: Owner, uid: str, body: UserPatch, session: DB) -> dict[str, Any]:
    user = session.get(User, uid)
    if user is None:
        raise HTTPException(404, "User not found")
    owners = (
        session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "owner", User.active.is_(True))
        )
        or 0
    )
    losing_owner = user.role == "owner" and (
        (body.role is not None and body.role != "owner") or body.active is False
    )
    if losing_owner and owners <= 1:
        raise HTTPException(422, "At least one active owner must remain.")
    changes: dict[str, Any] = {}
    if body.role is not None:
        if body.role not in RANK:
            raise HTTPException(422, f"Unknown role {body.role}.")
        user.role = changes["role"] = body.role
    if body.active is not None:
        user.active = changes["active"] = body.active
    if body.password:
        check_strength(body.password)
        user.password_hash = hash_password(body.password)
        changes["password"] = "reset"  # noqa: S105 - audit label, not a secret
    if changes:
        revoke_all_for(session, uid)  # role or password changes end existing sessions
        record_event(session, "user", uid, "user_changed", user=owner.id, payload=changes)
    return {**user_view(user), "active": user.active}


@router.post("/quotes/{qid}/link/revoke")
def revoke_quote_link(owner: Owner, qid: str, session: DB) -> dict[str, Any]:
    links.revoke(session, "quote", qid, owner.id)
    return links.link_status(session, "quote", qid)


@router.post("/quotes/{qid}/link/reissue")
def reissue_quote_link(owner: Owner, qid: str, session: DB) -> dict[str, Any]:
    token = links.reissue(session, "quote", qid, owner.id)
    return {"token": token, **links.link_status(session, "quote", qid)}


@router.get("/quotes/{qid}/link")
def quote_link(_m: Manager, qid: str, session: DB) -> dict[str, Any]:
    return links.link_status(session, "quote", qid)


@router.post("/changes/{cid}/link/revoke")
def revoke_change_link(owner: Owner, cid: str, session: DB) -> dict[str, Any]:
    links.revoke(session, "change", cid, owner.id)
    return links.link_status(session, "change", cid)


@router.post("/admin/starter-catalogue")
def starter_catalogue(owner: Owner, session: DB) -> dict[str, Any]:
    """Load the indicative (unverified) materials, labour rates and settings into an empty
    workspace. Never adds customers, enquiries or projects (section 3.2)."""
    if (session.scalar(select(func.count()).select_from(MaterialRow)) or 0) > 0:
        raise HTTPException(422, "The catalogue is not empty.")
    seed_reference_data(session)
    record_event(session, "settings", "catalogue", "starter_catalogue_loaded", user=owner.id)
    return {"ok": True}


@router.post("/privacy/export")
def privacy_export(owner: Owner, body: CustomerIn, session: DB) -> dict[str, Any]:
    return privacy.export_customer(session, body.customer_name, owner.id)


@router.post("/privacy/anonymise")
def privacy_anonymise(owner: Owner, body: CustomerIn, session: DB) -> dict[str, Any]:
    return privacy.anonymise_customer(session, body.customer_name, owner.id)
