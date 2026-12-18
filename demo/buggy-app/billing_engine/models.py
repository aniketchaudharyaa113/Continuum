"""Data models for multi-currency billing quotes."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Union

AmountInput = Union[Decimal, float, int, str]


@dataclass(frozen=True)
class QuoteRequest:
    account_id: str
    amount: AmountInput
    from_currency: str
    to_currency: str
    region: str
    tier: str = "standard"
    tax_exempt: bool = False


@dataclass(frozen=True)
class QuoteResult:
    account_id: str
    base_amount: Decimal
    converted_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    region: str
    cache_hit: bool = False
