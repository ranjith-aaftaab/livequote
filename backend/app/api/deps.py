"""Engine and session dependency shared by all routers."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import make_engine, session_scope
from app.paths import REPO_ROOT

DEFAULT_DB = f"sqlite:///{REPO_ROOT / 'backend' / 'livequote.db'}"
_ENGINE: Engine | None = None


def get_engine() -> Engine:
    global _ENGINE  # noqa: PLW0603 - one engine per process
    if _ENGINE is None:
        _ENGINE = make_engine(get_settings().database_url or DEFAULT_DB)
    return _ENGINE


def db() -> Iterator[Session]:
    with session_scope(get_engine()) as session:
        yield session


DB = Annotated[Session, Depends(db)]
