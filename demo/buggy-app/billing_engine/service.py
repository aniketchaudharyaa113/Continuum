"""Main quote calculation service combining rate conversion, tax, and caching."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from .cache import QuoteCache
from .models import QuoteRequest, QuoteResult
from .rates import RateProvider, quantize_money
from .tax import compute_tax


class BillingService:
    """Computes idempotent, tax-aware multi-currency quotes with caching."""

    def __init__(
        self,
        *,
        rate_provider: RateProvider | None = None,
        cache: QuoteCache | None = None,
    ) -> None:
        self.rate_provider = rate_provider or RateProvider()
        self.cache = cache or QuoteCache()

    def quote(self, req: QuoteRequest) -> QuoteResult:
        cached = self.cache.lookup(req)
        if cached is not None:
            return replace(cached, cache_hit=True)

        dst_currency = req.to_currency.strip().upper()
        base_amount = quantize_money(Decimal(str(req.amount)), req.from_currency.strip().upper())
        converted = self.rate_provider.convert(req.amount, req.from_currency, dst_currency)
        tax_amount = compute_tax(
            converted,
            req.region,
            currency=dst_currency,
            tax_exempt=req.tax_exempt,
        )
        total = quantize_money(converted + tax_amount, dst_currency)

        result = QuoteResult(
            account_id=req.account_id.strip(),
            base_amount=base_amount,
            converted_amount=converted,
            tax_amount=tax_amount,
            total_amount=total,
            currency=dst_currency,
            region=req.region.strip().lower(),
            cache_hit=False,
        )
        self.cache.store(req, result)
        return result
