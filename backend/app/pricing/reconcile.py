"""RECONCILE: invoice = frozen baseline + approved change deltas, to the cent."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.pricing.lines import Line
from app.pricing.money import D


@dataclass(frozen=True)
class Reconciliation:
    expected_net: Decimal
    invoice_net: Decimal
    difference: Decimal
    reason: str | None

    @property
    def passes(self) -> bool:
        return self.difference == 0 or bool(self.reason and self.reason.strip())


class ReconciliationError(ValueError):
    """The invoice deviates from baseline plus deltas and no reason was given."""


def reconcile(
    baseline: Iterable[Line],
    approved_deltas: Iterable[Line],
    invoice: Iterable[Line],
    deviation_reason: str | None = None,
) -> Reconciliation:
    expected = sum((ln.total for ln in baseline), D(0)) + sum(
        (ln.total for ln in approved_deltas), D(0)
    )
    actual = sum((ln.total for ln in invoice), D(0))
    result = Reconciliation(expected, actual, actual - expected, deviation_reason)
    if not result.passes:
        raise ReconciliationError(
            f"invoice net {actual} differs from baseline plus approved changes {expected} "
            f"by {actual - expected}; a reason is required"
        )
    return result
