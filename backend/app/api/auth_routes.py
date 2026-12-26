"""Sign-in, sign-out, first-run setup and the current user (v3 section 3.1)."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import DB
from app.auth.deps import CSRF_COOKIE, SESSION_COOKIE, Viewer
from app.auth.service import (
    AuthError,
    authenticate,
    complete_setup,
    issue_session,
    resolve_session,
    revoke_session,
    setup_needed,
)
from app.config import get_settings
from app.db.models import User, record_event
from app.security.links import client_ip, ip_hash
from app.security.ratelimit import LOGIN, LOGIN_IP

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class SetupIn(BaseModel):
    token: str = Field(max_length=200)
    email: str = Field(max_length=200)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=200)


def user_view(user: User) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


def _set_cookies(response: Response, raw: str, csrf: str, max_age: int) -> None:
    secure = get_settings().cookie_secure
    response.set_cookie(
        SESSION_COOKIE, raw, max_age=max_age, httponly=True, secure=secure, samesite="lax", path="/"
    )
    # Readable by the page so it can echo it in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=secure, samesite="lax", path="/"
    )


def _login_response(session: DB, response: Response, user: User) -> dict[str, Any]:
    ttl = get_settings().session_ttl_hours
    issued = issue_session(session, user, ttl)
    _set_cookies(response, issued.raw, issued.csrf, ttl * 3600)
    return {**user_view(user), "csrf": issued.csrf}


@router.get("/setup-status")
def setup_status(session: DB) -> dict[str, bool]:
    return {"needed": setup_needed(session), "demo": get_settings().is_demo}


@router.post("/setup")
def setup(body: SetupIn, request: Request, response: Response, session: DB) -> dict[str, Any]:
    if not LOGIN_IP.allow("setup:" + client_ip(request)):
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    try:
        user = complete_setup(session, body.token, body.email, body.name, body.password)
    except AuthError as exc:
        raise HTTPException(403, str(exc)) from exc
    return _login_response(session, response, user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, session: DB) -> dict[str, Any]:
    ip = client_ip(request)
    key = body.email.strip().lower()
    if not LOGIN_IP.allow(ip):
        raise HTTPException(429, "Too many sign-in attempts from this network. Please wait.")
    wait = LOGIN.locked_for(key)
    if wait > 0:
        raise HTTPException(429, f"Too many failed attempts. Try again in {int(wait) + 1} seconds.")
    try:
        user = authenticate(session, body.email, body.password)
    except AuthError as exc:
        LOGIN.failure(key)
        record_event(
            session,
            "auth",
            key[:80],
            "login_failed",
            user="anonymous",
            payload={"ip_hash": ip_hash(ip)},
        )
        raise HTTPException(401, str(exc)) from exc
    LOGIN.success(key)
    record_event(session, "auth", user.id, "login", user=user.id, payload={"ip_hash": ip_hash(ip)})
    return _login_response(session, response, user)


@router.post("/logout")
def logout(request: Request, response: Response, session: DB) -> dict[str, bool]:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        found = resolve_session(session, raw)
        if found is not None:
            sent = request.headers.get("x-csrf-token", "")
            if sent != found[0].csrf:
                raise HTTPException(403, "Security check failed. Reload the page and try again.")
        revoke_session(session, raw)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: Viewer, request: Request, session: DB) -> dict[str, Any]:
    raw = request.cookies.get(SESSION_COOKIE, "")
    found = resolve_session(session, raw)
    csrf = found[0].csrf if found else ""
    return {**user_view(user), "csrf": csrf, "demo": get_settings().is_demo}
