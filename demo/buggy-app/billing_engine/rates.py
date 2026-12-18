"""FX rate lookup and currency conversion service."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, Tuple

from .models import AmountInput
from .rounding import round_monetary

DEFAULT_FX_RATES: Dict[Tuple[str, str], Decimal] = {
    ("USD", "USD"): Decimal("1.00"),
    ("USD", "EUR"): Decimal("0.92"),
    ("EUR", "USD"): Decimal("1.09"),
    ("USD", "GBP"): Decimal("0.79"),
    ("GBP", "USD"): Decimal("1.27"),
    ("USD", "CAD"): Decimal("1.36"),
    ("USD", "INR"): Decimal("84.00"),
    ("USD", "JPY"): Decimal("154.00"),
}


class RateProvider:
    """Simulates an external FX rate feed and counts upstream calls."""

    def __init__(
        self,
        rates: Dict[Tuple[str, str], Decimal] | None = None,
        *,
        rounding_mode: str = "ROUND_HALF_EVEN",
    ) -> None:
        self._rates = dict(rates or DEFAULT_FX_RATES)
        self._rounding_mode = rounding_mode
        self.lookup_calls = 0

    def convert(self, amount: AmountInput, from_currency: str, to_currency: str) -> Decimal:
        self.lookup_calls += 1
        src = from_currency.strip().upper()
        dst = to_currency.strip().upper()
        dec_amount = Decimal(str(amount))
        if src == dst:
            return round_monetary(dec_amount, dst, mode=self._rounding_mode)
        rate = self._rates.get((src, dst))
        if rate is None:
            raise ValueError(f"Unsupported FX pair: {src}->{dst}")
        return round_monetary(dec_amount * rate, dst, mode=self._rounding_mode)
