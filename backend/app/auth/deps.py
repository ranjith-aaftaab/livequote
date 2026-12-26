"""FastAPI dependencies: who is calling, may they do this, and is the request same-site."""

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.api.deps import DB
from app.auth.service import RANK, resolve_session
from app.db.models import User

SESSION_COOKIE = "lq_session"
CSRF_COOKIE = "lq_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def current_user(request: Request, session: DB) -> User:
    raw = request.cookies.get(SESSION_COOKIE)
    found = resolve_session(session, raw) if raw else None
    if found is None:
        raise HTTPException(401, "Please sign in.")
    auth_session, user = found
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, auth_session.csrf):
            raise HTTPException(403, "Security check failed. Reload the page and try again.")
    request.state.user = user
    return user


def _require(min_role: str) -> Callable[[User], User]:
    def dependency(user: Annotated[User, Depends(current_user)]) -> User:
        if RANK[user.role] < RANK[min_role]:
            raise HTTPException(403, f"This needs the {min_role} role.")
        return user

    dependency.__name__ = f"require_{min_role}"
    dependency.__lq_auth__ = min_role  # type: ignore[attr-defined]  # read by the route audit test
    return dependency


require_viewer = _require("viewer")
require_supervisor = _require("supervisor")
require_manager = _require("manager")
require_owner = _require("owner")

Viewer = Annotated[User, Depends(require_viewer)]
Supervisor = Annotated[User, Depends(require_supervisor)]
Manager = Annotated[User, Depends(require_manager)]
Owner = Annotated[User, Depends(require_owner)]
