"""Orchestrates validation, discounting, caching, FX conversion, tax, and auditing."""
from __future__ import annotations

from decimal import Decimal

from .audit import AuditLog
from .cache import QuoteCache
from .config import BillingConfig
from .discounts import apply_discount
from .models import QuoteRequest, QuoteResult
from .rates import RateProvider
from .rounding import round_monetary
from .tax import compute_tax
from .validation import validate_quote_request


class PricingService:
    """Computes tax-aware, discounted, cached multi-currency pricing quotes."""

    def __init__(
        self,
        *,
        config: BillingConfig | None = None,
        rate_provider: RateProvider | None = None,
        cache: QuoteCache | None = None,
        audit_log: AuditLog | None = None,
    ) -> None:
        self.config = BillingConfig() if config is None else config
        self.rate_provider = (
            RateProvider(rounding_mode=self.config.default_rounding_mode)
            if rate_provider is None
            else rate_provider
        )
        self.cache = (
            QuoteCache(ttl_seconds=self.config.cache_ttl_seconds)
            if cache is None
            else cache
        )
        self.audit_log = AuditLog() if audit_log is None else audit_log

    def _compute_uncached(self, req: QuoteRequest) -> QuoteResult:
        src_currency = req.from_currency.strip().upper()
        dst_currency = req.to_currency.strip().upper()
        mode = self.config.default_rounding_mode

        raw_amount = Decimal(str(req.amount))
        base_amount = round_monetary(raw_amount, src_currency, mode=mode)
        if self.config.allow_tier_discounts:
            discounted = apply_discount(
                raw_amount,
                currency=src_currency,
                tier=req.tier,
                promo_code=req.promo_code,
                rounding_mode=mode,
            )
        else:
            discounted = base_amount

        converted = self.rate_provider.convert(discounted, src_currency, dst_currency)
        tax_amount = compute_tax(
            converted,
            req.region,
            currency=dst_currency,
            tax_exempt=req.tax_exempt,
            rounding_mode=mode,
        )
        total = round_monetary(converted + tax_amount, dst_currency, mode=mode)

        return QuoteResult(
            account_id=req.account_id.strip(),
            base_amount=base_amount,
            discounted_amount=discounted,
            converted_amount=converted,
            tax_amount=tax_amount,
            total_amount=total,
            currency=dst_currency,
            region=req.region.strip().lower(),
            tier=(req.tier or "starter").strip().lower(),
            cache_hit=False,
        )

    def quote(self, req: QuoteRequest) -> QuoteResult:
        validate_quote_request(
            req,
            strict_currency=self.config.strict_currency_validation,
        )
        result = self.cache.get_or_compute(req, self._compute_uncached)
        if self.config.emit_audit_events:
            self.audit_log.record(result)
        return result
