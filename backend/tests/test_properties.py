"""T31: property tests for sums, scaling and rounding."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from app.pricing.catalogue import load_policy
from app.pricing.engine import classify
from app.pricing.lines import Line, Source, SourceKind
from app.pricing.money import D, cents
from app.pricing.quote import QuoteDraft, totals
from tests.conftest import GOLDEN_TABLE, item, make_ctx

money = st.decimals(min_value=D("0.01"), max_value=D("5000"), places=2)
qty = st.decimals(min_value=D("0.001"), max_value=D("500"), places=3)
POLICY = load_policy()
CTX = make_ctx()


def _line(n: int, q: Decimal, p: Decimal, sourced: bool = True) -> Line:
    src = Source(SourceKind.CATALOGUE, "M-1") if sourced else None
    return Line(f"x.{n}", "x", "line", q, "pc", p, p, src, "")


@given(
    st.lists(st.tuples(qty, money), min_size=1, max_size=20),
    st.lists(st.tuples(qty, money), min_size=1, max_size=20),
)
def test_totals_are_additive(
    a: list[tuple[Decimal, Decimal]], b: list[tuple[Decimal, Decimal]]
) -> None:
    la = [_line(i, q, p) for i, (q, p) in enumerate(a)]
    lb = [_line(i + 100, q, p) for i, (q, p) in enumerate(b)]
    assert totals(la + lb, POLICY).net == totals(la, POLICY).net + totals(lb, POLICY).net


@given(qty, money)
def test_rounding_loses_at_most_half_a_cent_per_line(q: Decimal, p: Decimal) -> None:
    assert abs(_line(1, q, p).total - q * p) <= D("0.005")


@settings(max_examples=25, deadline=None)
@given(st.integers(min_value=1, max_value=40))
def test_scaling_quantity_scales_lines_linearly(n: int) -> None:
    one = classify(item("1", "table", **GOLDEN_TABLE), CTX).lines
    many = classify(item("1", "table", quantity=n, **GOLDEN_TABLE), CTX).lines
    for a, b in zip(one, many, strict=True):
        assert b.qty == a.qty * n
        assert b.unit_price == a.unit_price
        assert b.total == cents(a.qty * n * a.unit_price)
        assert abs(b.total - a.total * n) <= D("0.005") * (n + 1)


@given(st.lists(st.tuples(qty, money, st.booleans()), min_size=1, max_size=15))
def test_any_unsourced_line_blocks_sending(rows: list[tuple[Decimal, Decimal, bool]]) -> None:
    draft = QuoteDraft([], [_line(i, q, p, s) for i, (q, p, s) in enumerate(rows)])
    assert draft.sendable == all(s for _, _, s in rows)


def test_cents_is_half_up() -> None:
    assert cents(D("0.005")) == D("0.01")
    assert cents(D("2.665")) == D("2.67")
    assert cents(D("-0.005")) == D("-0.01")
