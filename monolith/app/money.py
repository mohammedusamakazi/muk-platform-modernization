"""The monolith stores money as NUMERIC dollars; the public API speaks integer cents."""

from decimal import ROUND_HALF_UP, Decimal

CURRENCY = "USD"


def to_cents(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_cents(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))
