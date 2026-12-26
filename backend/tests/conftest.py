import os

# v3: the API module reads settings at import. Tests run as an in-memory demo workspace with
# one demo account per role (DEMO_PASSWORD) and non-Secure cookies (TestClient speaks http).
os.environ.setdefault("APP_ENV", "demo")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("DEMO_PASSWORD", "test-demo-password-1")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("LOG_LEVEL", "WARNING")

from collections.abc import Iterator
from datetime import date
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.orm import Session

from app.db.models import make_engine
from app.pricing.catalogue import load_labour, load_materials, load_policy
from app.pricing.engine import ItemRequest, PricingContext
from app.pricing.money import D
from app.pricing.templates import load_templates

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

TODAY = date(2026, 12, 15)


def make_ctx() -> PricingContext:
    return PricingContext(load_templates(), load_materials(), load_labour(), load_policy(), TODAY)


@pytest.fixture(scope="session")
def ctx() -> PricingContext:
    return make_ctx()


@pytest.fixture
def session() -> Iterator[Session]:
    engine = make_engine()
    with Session(engine) as s:
        yield s


def item(
    ref: str, template: str | None, confidence: str = "0.95", quantity: int = 1, **params: str
) -> ItemRequest:
    return ItemRequest(ref, f"{template} item", template, params, D(confidence), quantity=quantity)


GOLDEN_TABLE = {
    "length": "1600",
    "width": "800",
    "height": "750",
    "top_material": "oak",
    "top_thickness": "27",
    "base_type": "steel",
    "finish": "hard_wax_oil",
}


DEMO_PASSWORD = os.environ["DEMO_PASSWORD"]


def login_as(client: "TestClient", role: str) -> "TestClient":
    """Sign a TestClient in as the demo account for `role` and attach the CSRF header."""
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    r = client.post(
        "/auth/login", json={"email": f"{role}@demo.livequote.app", "password": DEMO_PASSWORD}
    )
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return client
