"""Tier and promotional discount calculations."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .rounding import round_monetary

TIER_DISCOUNT_RATES: Dict[str, Decimal] = {
    "starter": Decimal("0.00"),
    "growth": Decimal("0.05"),
    "enterprise": Decimal("0.12"),
}

PROMO_CODES: Dict[str, Decimal] = {
    "ANNUAL10": Decimal("0.10"),
    "PARTNER5": Decimal("0.05"),
}


def compute_discount_rate(tier: str, promo_code: str = "") -> Decimal:
    tier_key = (tier or "starter").strip().lower()
    if tier_key not in TIER_DISCOUNT_RATES:
        raise ValueError(f"Unknown billing tier: {tier!r}")
    rate = TIER_DISCOUNT_RATES[tier_key]
    promo_key = (promo_code or "").strip().upper()
    if promo_key:
        if promo_key not in PROMO_CODES:
            raise ValueError(f"Unknown promo code: {promo_code!r}")
        rate = min(Decimal("0.30"), rate + PROMO_CODES[promo_key])
    return rate


def apply_discount(
    amount: Decimal,
    *,
    currency: str,
    tier: str = "starter",
    promo_code: str = "",
    rounding_mode: str = "ROUND_HALF_EVEN",
) -> Decimal:
    rate = compute_discount_rate(tier, promo_code)
    if rate == Decimal("0.00"):
        return round_monetary(amount, currency, mode=rounding_mode)
    discounted = amount * (Decimal("1.00") - rate)
    return round_monetary(discounted, currency, mode=rounding_mode)
