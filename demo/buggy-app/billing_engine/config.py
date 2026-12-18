"""Runtime configuration defaults for pricing, caching, and rounding."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BillingConfig:
    cache_ttl_seconds: float = 5.0
    default_rounding_mode: str = "ROUND_HALF_EVEN"
    allow_tier_discounts: bool = True
    emit_audit_events: bool = True
    strict_currency_validation: bool = True
