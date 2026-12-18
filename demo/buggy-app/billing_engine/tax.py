"""Regional tax schedule and calculation."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .rates import quantize_money

REGION_TAX_RATES: Dict[str, Decimal] = {
    "us-tx": Decimal("0.0625"),
    "us-ca": Decimal("0.0825"),
    "us-ny": Decimal("0.08875"),
    "us": Decimal("0.0500"),
    "eu-de": Decimal("0.1900"),
    "eu-fr": Decimal("0.2000"),
    "eu": Decimal("0.1500"),
    "uk": Decimal("0.2000"),
    "in": Decimal("0.1800"),
}


def lookup_tax_rate(region: str) -> Decimal:
    cleaned = (region or "").strip().lower()
    if cleaned in REGION_TAX_RATES:
        return REGION_TAX_RATES[cleaned]
    prefix = cleaned.split("-")[0] if "-" in cleaned else cleaned
    if prefix in REGION_TAX_RATES:
        return REGION_TAX_RATES[prefix]
    raise ValueError(f"Unknown tax region: {region!r}")


def compute_tax(
    amount: Decimal,
    region: str,
    *,
    currency: str,
    tax_exempt: bool = False,
) -> Decimal:
    if tax_exempt:
        return quantize_money(Decimal("0"), currency)
    rate = lookup_tax_rate(region)
    return quantize_money(amount * rate, currency)
