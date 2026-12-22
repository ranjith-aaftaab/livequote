from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.db.models import make_engine
from app.pricing.catalogue import load_labour, load_materials, load_policy
from app.pricing.engine import ItemRequest, PricingContext
from app.pricing.money import D
from app.pricing.templates import load_templates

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
