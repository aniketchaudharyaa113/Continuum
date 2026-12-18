"""Currency conversion and monetary rounding helpers."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Tuple

from .models import AmountInput

DEFAULT_FX_RATES: Dict[Tuple[str, str], Decimal] = {
    ("USD", "USD"): Decimal("1.00"),
    ("USD", "EUR"): Decimal("0.92"),
    ("EUR", "USD"): Decimal("1.09"),
    ("USD", "GBP"): Decimal("0.79"),
    ("GBP", "USD"): Decimal("1.27"),
    ("USD", "INR"): Decimal("84.00"),
}

ZERO_DECIMAL_CURRENCIES = frozenset({"JPY", "KRW"})


def quantize_money(amount: Decimal, currency: str) -> Decimal:
    code = currency.strip().upper()
    step = Decimal("1") if code in ZERO_DECIMAL_CURRENCIES else Decimal("0.01")
    return amount.quantize(step, rounding=ROUND_HALF_UP)


class RateProvider:
    """Simulated FX rate provider that counts upstream lookups."""

    def __init__(self, rates: Dict[Tuple[str, str], Decimal] | None = None) -> None:
        self._rates = dict(rates or DEFAULT_FX_RATES)
        self.lookup_calls = 0

    def convert(self, amount: AmountInput, from_currency: str, to_currency: str) -> Decimal:
        self.lookup_calls += 1
        src = from_currency.strip().upper()
        dst = to_currency.strip().upper()
        dec_amount = Decimal(str(amount))
        if src == dst:
            return quantize_money(dec_amount, dst)
        rate = self._rates.get((src, dst))
        if rate is None:
            raise ValueError(f"Unsupported FX pair: {src}->{dst}")
        return quantize_money(dec_amount * rate, dst)
