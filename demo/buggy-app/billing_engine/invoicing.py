"""Multi-line invoice calculation and summary aggregation."""
from __future__ import annotations

from decimal import Decimal
from typing import Iterable, List

from .models import InvoiceLine, InvoiceSummary, QuoteResult
from .rounding import round_monetary
from .service import PricingService


def build_invoice(
    account_id: str,
    lines: Iterable[InvoiceLine],
    *,
    service: PricingService | None = None,
    target_currency: str = "USD",
) -> InvoiceSummary:
    svc = service or PricingService()
    results: List[QuoteResult] = []
    subtotal = Decimal("0")
    tax_total = Decimal("0")

    for line in lines:
        res = svc.quote(line.request)
        results.append(res)
        subtotal += res.converted_amount
        tax_total += res.tax_amount

    currency = target_currency.strip().upper()
    subtotal_rounded = round_monetary(subtotal, currency, mode=svc.config.default_rounding_mode)
    tax_rounded = round_monetary(tax_total, currency, mode=svc.config.default_rounding_mode)
    grand_total = round_monetary(
        subtotal_rounded + tax_rounded,
        currency,
        mode=svc.config.default_rounding_mode,
    )

    return InvoiceSummary(
        account_id=account_id.strip(),
        currency=currency,
        lines=results,
        subtotal_amount=subtotal_rounded,
        tax_amount=tax_rounded,
        total_amount=grand_total,
    )
