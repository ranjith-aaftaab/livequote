"""Decimal helpers. All money is rounded half up, exactly once per line (DECISIONS D2)."""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
QTY = Decimal("0.001")
UNIT_COST = Decimal("0.0001")


def D(value: object) -> Decimal:  # noqa: N802 - conventional short name for Decimal
    """Convert int, str or Decimal to Decimal without passing through float."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        raise TypeError("floats are not accepted for money or quantities")
    return Decimal(str(value))


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def qty3(value: Decimal) -> Decimal:
    return value.quantize(QTY, rounding=ROUND_HALF_UP)


def unit4(value: Decimal) -> Decimal:
    return value.quantize(UNIT_COST, rounding=ROUND_HALF_UP)


def ceil_int(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1), rounding=ROUND_CEILING)
