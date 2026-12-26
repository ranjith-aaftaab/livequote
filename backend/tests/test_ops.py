"""v3 U0/U1 operations: settings validation, setup token, migrations, backups, DSGVO, users."""

import os
import sqlite3
import tarfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app.api import main
from app.auth import service as auth
from app.auth.passwords import WeakPasswordError
from app.config import ConfigError, load_settings
from app.db.migrate import alembic_config
from app.db.models import Base, Enquiry, make_engine
from app.ops.backup import prune, run_backup
from tests.conftest import login_as


def test_production_settings_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "*")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigError) as err:
        load_settings()
    msg = str(err.value)
    assert "SECRET_KEY" in msg and "CORS_ORIGINS" in msg and "DATABASE_URL" in msg
    assert "DEMO_PASSWORD" in msg  # set by the test env, not allowed in production
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ConfigError):
        load_settings()


def test_production_settings_ok_and_customer_data_off_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    monkeypatch.setenv("SECRET_KEY", "k" * 40)
    monkeypatch.setenv("DATABASE_URL", "sqlite:////data/livequote.db")
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    s = load_settings()
    assert s.is_production and s.cookie_secure and not s.ai_send_customer_data


def test_first_run_setup_token_creates_the_owner() -> None:
    engine = make_engine()
    with Session(engine) as s:
        token = auth.ensure_setup_token(s)
        assert token and auth.setup_needed(s)
        with pytest.raises(auth.AuthError):
            auth.complete_setup(s, "wrong", "boss@shopfitco.de", "Boss", "long-enough-pass-1")
        with pytest.raises(WeakPasswordError):
            auth.complete_setup(s, token, "boss@shopfitco.de", "Boss", "short")
        owner = auth.complete_setup(s, token, "Boss@ShopfitCo.de", "Boss", "long-enough-pass-1")
        assert (owner.role, owner.email) == ("owner", "boss@shopfitco.de")
        assert owner.password_hash.startswith("$argon2id$")
        with pytest.raises(auth.AuthError):
            auth.complete_setup(s, token, "x@shopfitco.de", "X", "long-enough-pass-1")
        assert auth.ensure_setup_token(s) is None


def _triggers(path: Path) -> set[str]:
    con = sqlite3.connect(path)
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    con.close()
    return names


def test_alembic_builds_the_same_schema_and_keeps_history_append_only(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'lq.db'}"
    engine = make_engine(url)
    tables = set(inspect(engine).get_table_names())
    assert set(Base.metadata.tables) <= tables and "alembic_version" in tables
    with engine.begin() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002_v3_auth"
        c.execute(
            text(
                "INSERT INTO events (entity, entity_id, kind, user, payload, at) "
                "VALUES ('x','1','k','u','{}', '2026-01-01')"
            )
        )
    with pytest.raises(DatabaseError), engine.begin() as c:
        c.execute(text("UPDATE events SET kind='changed'"))
    assert "events_no_update" in _triggers(tmp_path / "lq.db")
    make_engine(url)  # second start is a no-op


def test_v2_database_is_stamped_and_upgraded(tmp_path: Path) -> None:
    from alembic import command

    url = f"sqlite:///{tmp_path / 'v2.db'}"
    engine = create_engine(url)
    with engine.begin() as c:
        cfg = alembic_config()
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "0001_v2_baseline")
        c.execute(text("DROP TABLE alembic_version"))  # what a v2 create_all file looks like
    engine.dispose()
    upgraded = make_engine(url)
    cols = {c["name"] for c in inspect(upgraded).get_columns("events")}
    assert {"user_id", "role"} <= cols
    assert "users" in inspect(upgraded).get_table_names()


def test_backup_is_consistent_and_retention_prunes(tmp_path: Path) -> None:
    db = tmp_path / "lq.db"
    engine = make_engine(f"sqlite:///{db}")
    with Session(engine) as s:
        s.add(Enquiry(id="E-900", title="t", channel="text", text="hello"))
        s.commit()
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "a.txt").write_text("photo placeholder")
    out = run_backup(f"sqlite:///{db}", str(uploads), str(tmp_path / "bk"), 14)
    with tarfile.open(out) as tar:
        names = tar.getnames()
        assert "livequote.db" in names and "uploads/a.txt" in names
        tar.extract("livequote.db", tmp_path / "restore", filter="data")
    con = sqlite3.connect(tmp_path / "restore" / "livequote.db")
    assert con.execute("SELECT title FROM enquiries WHERE id='E-900'").fetchone() == ("t",)
    con.close()
    old = tmp_path / "bk" / "livequote-20000101T000000Z.tar.gz"
    old.write_bytes(b"x")
    os.utime(old, (946684800, 946684800))
    assert prune(tmp_path / "bk", 14) == [old]


def test_user_admin_keeps_one_owner_and_revokes_sessions() -> None:
    owner = login_as(TestClient(main.app), "owner")
    users = owner.get("/users").json()
    assert {u["role"] for u in users} >= {"owner", "manager", "supervisor", "viewer"}
    me = next(u for u in users if u["role"] == "owner")
    assert owner.patch(f"/users/{me['id']}", json={"role": "viewer"}).status_code == 422
    new = owner.post(
        "/users",
        json={
            "email": "fitter@shopfitco.de",
            "name": "Marta",
            "role": "supervisor",
            "password": "marta-strong-pass-1",
        },
    )
    assert new.status_code == 200, new.text
    marta = TestClient(main.app)
    r = marta.post(
        "/auth/login", json={"email": "fitter@shopfitco.de", "password": "marta-strong-pass-1"}
    )
    assert r.status_code == 200
    assert owner.patch(f"/users/{new.json()['id']}", json={"role": "viewer"}).status_code == 200
    assert marta.get("/auth/me").status_code == 401  # role change ended her session


def test_privacy_export_and_anonymise() -> None:
    owner = login_as(TestClient(main.app), "owner")
    owner.post("/demo/reset")
    manager = login_as(TestClient(main.app), "manager")
    created = manager.post(
        "/enquiries",
        json={
            "title": "Kiosk",
            "channel": "text",
            "text": "Call me on 0911 123456, Jana Beck",
            "customer_name": "Jana Beck",
            "postcode": "90402",
        },
    ).json()
    owner = login_as(TestClient(main.app), "owner")
    export = owner.post("/privacy/export", json={"customer_name": "jana beck"}).json()
    assert export["enquiries"][0]["id"] == created["id"]
    report = owner.post("/privacy/anonymise", json={"customer_name": "Jana Beck"}).json()
    assert report["anonymised"] == {"enquiries": 1, "name_and_postcode": True}
    e = owner.get(f"/enquiries/{created['id']}").json()
    assert "Jana" not in str(e) and "0911" not in str(e)
    after = owner.post("/privacy/export", json={"customer_name": "Jana Beck"}).json()
    assert after["enquiries"] == []
