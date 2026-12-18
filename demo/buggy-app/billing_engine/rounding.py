"""Monetary rounding utilities."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import List

from .currencies import get_currency_spec

_ROUNDING_MODES = {
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
    "ROUND_HALF_UP": ROUND_HALF_UP,
}


def round_monetary(
    amount: Decimal,
    currency: str,
    *,
    mode: str = "ROUND_HALF_EVEN",
) -> Decimal:
    """Quantize an amount to the currency minor unit."""
    spec = get_currency_spec(currency)
    quantum = Decimal("1") if spec.minor_units == 0 else Decimal("10") ** (-spec.minor_units)
    rounding = _ROUNDING_MODES.get(mode)
    if rounding is None:
        raise ValueError(f"Unsupported rounding mode: {mode!r}")
    return amount.quantize(quantum, rounding=rounding)


def round_tax(amount: Decimal, currency: str, *, mode: str = "ROUND_HALF_EVEN") -> Decimal:
    return round_monetary(amount, currency, mode=mode)


def allocate_remainder(total: Decimal, weights: List[Decimal], currency: str) -> List[Decimal]:
    """Allocate a rounded total proportionally across lines."""
    if not weights:
        return []
    weight_sum = sum(weights, Decimal("0"))
    if weight_sum <= 0:
        return [round_monetary(Decimal("0"), currency) for _ in weights]
    raw_shares = [round_monetary((total * w) / weight_sum, currency) for w in weights]
    diff = total - sum(raw_shares, Decimal("0"))
    if diff != 0:
        raw_shares[-1] = round_monetary(raw_shares[-1] + diff, currency)
    return raw_shares
