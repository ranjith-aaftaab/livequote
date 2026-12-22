"""Priced lines and their sources. A line without a source can never be sent (guardrail 2)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.pricing.money import cents


class ItemClass(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"


class Reason(StrEnum):
    NO_TEMPLATE = "NO_TEMPLATE"
    MISSING_PARAMETER = "MISSING_PARAMETER"
    MISSING_PRICE = "MISSING_PRICE"
    STALE_PRICE = "STALE_PRICE"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    CUSTOM_BUILD = "CUSTOM_BUILD"


class SourceKind(StrEnum):
    CATALOGUE = "catalogue"
    LABOUR = "labour"
    POLICY = "policy"
    MANUAL = "manual"
    CHANGE = "change"


@dataclass(frozen=True)
class Source:
    kind: SourceKind
    ref: str
    price_date: date | None = None
    template_ref: str | None = None
    user: str | None = None
    reason: str | None = None

    def label(self) -> str:
        if self.kind is SourceKind.CATALOGUE and self.price_date:
            return f"{self.ref}, price of {self.price_date.isoformat()}"
        if self.kind is SourceKind.MANUAL:
            return f"manual by {self.user}: {self.reason}"
        return self.ref


@dataclass(frozen=True)
class Line:
    """One quote position. unit_cost is internal, unit_price is what the customer sees."""

    line_id: str
    item_ref: str
    description: str
    qty: Decimal
    unit: str
    unit_cost: Decimal
    unit_price: Decimal
    source: Source | None
    calculation: str
    optional: bool = False

    @property
    def total(self) -> Decimal:
        return cents(self.qty * self.unit_price)

    @property
    def cost_total(self) -> Decimal:
        return cents(self.qty * self.unit_cost)

    @property
    def is_sourced(self) -> bool:
        if self.source is None:
            return False
        if self.source.kind is SourceKind.MANUAL:
            return bool(self.source.user and self.source.reason)
        return bool(self.source.ref)
