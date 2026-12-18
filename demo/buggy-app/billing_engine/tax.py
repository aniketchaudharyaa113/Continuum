"""Regional VAT, GST, and sales-tax rules."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .currencies import extract_country_code
from .rounding import round_tax

REGION_TAX_RATES: Dict[str, Decimal] = {
    "us-tx": Decimal("0.0625"),
    "us-wa": Decimal("0.0650"),
    "us-ca": Decimal("0.0825"),
    "us-ny": Decimal("0.08875"),
    "us": Decimal("0.0800"),
    "eu-de": Decimal("0.1900"),
    "eu-fr": Decimal("0.2000"),
    "eu-nl": Decimal("0.2100"),
    "eu": Decimal("0.1500"),
    "uk": Decimal("0.2000"),
    "ca": Decimal("0.1300"),
    "in": Decimal("0.1800"),
}


def resolve_tax_rate(region: str) -> Decimal:
    cleaned = (region or "").strip().lower().replace("_", "-")
    if cleaned in REGION_TAX_RATES:
        return REGION_TAX_RATES[cleaned]
    primary = extract_country_code(cleaned)
    if primary in REGION_TAX_RATES:
        return REGION_TAX_RATES[primary]
    raise ValueError(f"Unknown tax jurisdiction: {region!r}")


def compute_tax(
    amount: Decimal,
    region: str,
    *,
    currency: str,
    tax_exempt: bool = False,
    rounding_mode: str = "ROUND_HALF_EVEN",
) -> Decimal:
    if tax_exempt:
        return round_tax(Decimal("0"), currency, mode=rounding_mode)
    rate = resolve_tax_rate(region)
    return round_tax(amount * rate, currency, mode=rounding_mode)
