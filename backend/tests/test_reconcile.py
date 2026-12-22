"""T14 (engine level) and T30: invoice = baseline + approved deltas, or a stated reason."""

from dataclasses import replace

import pytest

from app.pricing.engine import PricingContext, classify
from app.pricing.money import D
from app.pricing.reconcile import ReconciliationError, reconcile
from tests.conftest import GOLDEN_TABLE, item


def test_t14_engine_invoice_equals_baseline_plus_deltas(ctx: PricingContext) -> None:
    baseline = list(classify(item("1", "table", **GOLDEN_TABLE), ctx).lines)
    delta = list(classify(item("C1", "table", **GOLDEN_TABLE), ctx).lines)
    result = reconcile(baseline, delta, baseline + delta)
    assert result.difference == D("0.00")
    assert result.expected_net == D("1438.80")


def test_t30_deviation_without_reason_rejected(ctx: PricingContext) -> None:
    baseline = list(classify(item("1", "table", **GOLDEN_TABLE), ctx).lines)
    edited = [*baseline[:-1], replace(baseline[-1], unit_price=D("60.00"))]
    with pytest.raises(ReconciliationError, match="reason is required"):
        reconcile(baseline, [], edited)
    ok = reconcile(baseline, [], edited, deviation_reason="assembly shorter than planned")
    assert ok.difference == D("-4.39")
