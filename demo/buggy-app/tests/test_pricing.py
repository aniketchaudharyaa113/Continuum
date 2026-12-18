"""Pricing quote integration tests."""
from __future__ import annotations

from decimal import Decimal

from billing_engine import PricingService, QuoteRequest


def test_post_window_seat_renewal_quote(seeded_service: PricingService, clock) -> None:
    clock.advance(20.0)
    total = seeded_service.quote(
        QuoteRequest(
            account_id="acct-acme",
            amount=Decimal("20.00"),
            from_currency="USD",
            to_currency="EUR",
            region="us-wa",
            tier="growth",
        )
    ).total_amount

    assert total == Decimal("18.62")


def test_growth_tier_overage_quote(seeded_service: PricingService, clock) -> None:
    clock.advance(6.0)
    total = seeded_service.quote(
        QuoteRequest(
            account_id="acct-global",
            amount=Decimal("5.50"),
            from_currency="USD",
            to_currency="GBP",
            region="us-wa",
            tier="growth",
        )
    ).total_amount

    assert total == Decimal("4.39")
