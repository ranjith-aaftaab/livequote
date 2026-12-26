"""Alembic environment. Uses the caller's connection when the app migrates itself."""

import os

from alembic import context
from sqlalchemy import create_engine

from app.db.models import Base, install_triggers

target_metadata = Base.metadata
config = context.config


def run() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()
        install_triggers(connection)
        return
    url = os.environ.get("DATABASE_URL", "sqlite:///./livequote.db")
    engine = create_engine(url)
    with engine.begin() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        install_triggers(conn)


run()
