"""Diagnostic CLI preview helper for pricing quotes."""
from __future__ import annotations

from decimal import Decimal

from .models import QuoteRequest
from .service import PricingService


def preview_quote(account_id: str, amount: str, region: str) -> str:
    svc = PricingService()
    res = svc.quote(
        QuoteRequest(
            account_id=account_id,
            amount=Decimal(amount),
            from_currency="USD",
            to_currency="EUR",
            region=region,
        )
    )
    return f"{res.account_id} [{res.region}] -> {res.total_amount} {res.currency}"
