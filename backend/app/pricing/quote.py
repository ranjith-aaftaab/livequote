"""Quote assembly, the send gate, manual lines and totals."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.pricing.catalogue import Policy
from app.pricing.engine import PricedItem
from app.pricing.lines import ItemClass, Line, Source, SourceKind
from app.pricing.money import D, cents, unit4


@dataclass(frozen=True)
class Totals:
    net: Decimal
    vat: Decimal
    gross: Decimal
    cost: Decimal
    margin_pct: Decimal
    below_margin_warning: bool


@dataclass
class QuoteDraft:
    items: list[PricedItem]
    lines: list[Line]
    resolved_items: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_items(cls, items: Iterable[PricedItem], extra: Iterable[Line] = ()) -> "QuoteDraft":
        item_list = list(items)
        return cls(item_list, [ln for it in item_list for ln in it.lines] + list(extra))

    def open_items(self) -> list[str]:
        return [
            it.request.item_ref
            for it in self.items
            if it.classification.item_class is ItemClass.YELLOW
            and it.request.item_ref not in self.resolved_items
        ]

    def blockers(self) -> list[str]:
        problems = [f"item {ref} is YELLOW and still open" for ref in self.open_items()]
        problems += [f"line {ln.line_id} has no source" for ln in self.lines if not ln.is_sourced]
        return problems

    @property
    def sendable(self) -> bool:
        return not self.blockers()

    def resolve_item(self, item_ref: str, replacement: Sequence[Line], user: str) -> None:
        """A person completes a YELLOW item. Every replacement line must carry a source."""
        if not replacement:
            raise ValueError("a resolved item needs at least one line")
        if any(not ln.is_sourced for ln in replacement):
            raise ValueError("every replacement line needs a source")
        self.lines = [ln for ln in self.lines if ln.item_ref != item_ref] + list(replacement)
        self.resolved_items[item_ref] = user


def manual_line(
    line_id: str,
    item_ref: str,
    *,
    description: str,
    qty: Decimal,
    unit: str,
    unit_price: Decimal,
    user: str,
    reason: str,
    policy: Policy,
    at: datetime,
) -> Line:
    """Manual positions need every field; cost is derived from the sell price via the markup."""
    if not (description.strip() and unit.strip() and user.strip() and reason.strip()):
        raise ValueError("manual line needs description, unit, user and reason")
    if qty <= 0 or unit_price < 0:
        raise ValueError("manual line needs a positive quantity and a non-negative unit price")
    price = cents(unit_price)
    return Line(
        line_id,
        item_ref,
        description,
        qty,
        unit,
        unit4(price / policy.markup),
        price,
        Source(SourceKind.MANUAL, f"manual@{at.isoformat()}", user=user, reason=reason),
        f"manual entry by {user}: {qty} {unit} x {price}",
    )


def totals(lines: Iterable[Line], policy: Policy) -> Totals:
    line_list = list(lines)
    net = sum((ln.total for ln in line_list), D(0))
    cost = sum((ln.cost_total for ln in line_list), D(0))
    vat = cents(net * policy.vat_rate)
    margin = D(0) if net == 0 else ((net - cost) / net).quantize(D("0.0001"))
    return Totals(net, vat, net + vat, cost, margin, margin < policy.min_margin_warning)
