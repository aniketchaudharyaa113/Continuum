"""Core domain models for pricing quotes and invoices."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Union

AmountInput = Union[Decimal, float, int, str]


@dataclass(frozen=True)
class QuoteRequest:
    account_id: str
    amount: AmountInput
    from_currency: str
    to_currency: str
    region: str
    tier: str = "starter"
    tax_exempt: bool = False
    promo_code: str = ""

    def to_canonical_dict(self) -> dict[str, object]:
        return {
            "v": "v2",
            "account_id": (self.account_id or "").strip(),
            "amount": str(Decimal(str(self.amount)).normalize()),
            "from_currency": (self.from_currency or "").strip().upper(),
            "to_currency": (self.to_currency or "").strip().upper(),
            "region": (self.region or "").strip().lower().replace("_", "-"),
            "tier": (self.tier or "starter").strip().lower(),
            "tax_exempt": bool(self.tax_exempt),
            "promo_code": (self.promo_code or "").strip().upper(),
        }


@dataclass(frozen=True)
class QuoteResult:
    account_id: str
    base_amount: Decimal
    discounted_amount: Decimal
    converted_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    region: str
    tier: str
    cache_hit: bool = False


@dataclass(frozen=True)
class InvoiceLine:
    description: str
    request: QuoteRequest


@dataclass(frozen=True)
class InvoiceSummary:
    account_id: str
    currency: str
    lines: List[QuoteResult] = field(default_factory=list)
    subtotal_amount: Decimal = Decimal("0.00")
    tax_amount: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")
