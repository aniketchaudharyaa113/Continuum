"""Startup catalog warmup fixtures and realistic settlement scenarios."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Sequence, Tuple

from .models import InvoiceLine, QuoteRequest
from .plans import catalog_warmup_requests
from .service import PricingService


def warm_quote_cache(service: PricingService) -> None:
    """Populate baseline quotes in cache to reduce initial FX provider latency."""
    for req in catalog_warmup_requests():
        service.quote(req)


def quarterly_invoice_lines() -> List[InvoiceLine]:
    """Return representative multi-line enterprise invoice items for settlement audit."""
    return [
        InvoiceLine(
            description="Seat license",
            request=QuoteRequest(
                account_id="acct-inv-1",
                amount=Decimal("200.00"),
                from_currency="USD",
                to_currency="USD",
                region="us-ca",
                tier="growth",
            ),
        ),
        InvoiceLine(
            description="Micro overage tier A",
            request=QuoteRequest(
                account_id="acct-inv-1",
                amount=Decimal("1.005"),
                from_currency="USD",
                to_currency="USD",
                region="us-ca",
                tax_exempt=True,
            ),
        ),
        InvoiceLine(
            description="Micro overage tier B",
            request=QuoteRequest(
                account_id="acct-inv-1",
                amount=Decimal("2.005"),
                from_currency="USD",
                to_currency="USD",
                region="us-ca",
                tax_exempt=True,
            ),
        ),
        InvoiceLine(
            description="Support add-on",
            request=QuoteRequest(
                account_id="acct-inv-1",
                amount=Decimal("50.00"),
                from_currency="USD",
                to_currency="USD",
                region="us-ca",
                tier="growth",
                tax_exempt=True,
            ),
        ),
    ]


CHECKOUT_REPLAY_SCHEDULE: Tuple[Tuple[float, str, str, str, str], ...] = (
    (0.0, "100", "usd", "eur", " EU-DE "),
    (4.0, "100.00", "USD", "EUR", "eu-de"),
    (6.0, "100.0", "Usd", "Eur", "EU_DE"),
    (4.0, "100.00", "USD", "EUR", " eu-de"),
)


def replay_checkout_window(
    service: PricingService,
    clock,
    schedule: Sequence[Tuple[float, str, str, str, str]] = CHECKOUT_REPLAY_SCHEDULE,
) -> List[Decimal]:
    """Replay canonicalized checkout requests across a sliding rate-feed window."""
    totals: List[Decimal] = []
    for delta, amt, src, dst, region in schedule:
        if delta:
            clock.advance(delta)
        totals.append(
            service.quote(
                QuoteRequest(
                    account_id="acct-beta",
                    amount=amt,
                    from_currency=src,
                    to_currency=dst,
                    region=region,
                )
            ).total_amount
        )
    return totals
