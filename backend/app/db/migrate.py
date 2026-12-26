"""Run Alembic migrations programmatically at startup (replaces ad-hoc create_all)."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

BACKEND = Path(__file__).resolve().parents[2]
logging.getLogger("alembic").setLevel(logging.WARNING)


def alembic_config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    return cfg


def upgrade_head(engine: Engine) -> None:
    cfg = alembic_config()
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        cfg.attributes["connection"] = conn
        if "enquiries" in tables and "alembic_version" not in tables:
            # A v2 database made by create_all. Bring it to the v2 baseline, then upgrade.
            command.stamp(cfg, "0001_v2_baseline")
        command.upgrade(cfg, "head")
