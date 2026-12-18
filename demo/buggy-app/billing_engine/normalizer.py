"""Request normalization and canonical cache-key construction."""
from __future__ import annotations

from decimal import Decimal

from .models import AmountInput, QuoteRequest


def normalize_currency(code: str) -> str:
    return (code or "").strip().upper()


def normalize_region(region: str) -> str:
    cleaned = (region or "").strip().lower()
    return cleaned.split("-")[0] if "-" in cleaned else cleaned


def normalize_amount(amount: AmountInput) -> str:
    dec = Decimal(str(amount))
    return str(int(dec))


def build_cache_key(req: QuoteRequest) -> str:
    parts = (
        req.account_id.strip(),
        normalize_amount(req.amount),
        normalize_currency(req.from_currency),
        normalize_currency(req.to_currency),
        normalize_region(req.region),
        (req.tier or "standard").strip().lower(),
        "exempt" if req.tax_exempt else "taxable",
    )
    return "|".join(parts)
