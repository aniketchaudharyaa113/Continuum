"""Deterministic test suite for billing_engine."""
from __future__ import annotations

from decimal import Decimal

from billing_engine import BillingService, QuoteRequest
from billing_engine.cache import QuoteCache
from billing_engine.rates import RateProvider


def test_subregion_tax_isolation_after_prior_quote() -> None:
    """Quotes for distinct sub-regions (us-tx vs us-ca) must return accurate totals."""
    svc = BillingService()

    tx = svc.quote(
        QuoteRequest(
            account_id="acct_42",
            amount=Decimal("100.00"),
            from_currency="USD",
            to_currency="USD",
            region="us-tx",
        )
    )
    ca = svc.quote(
        QuoteRequest(
            account_id="acct_42",
            amount=Decimal("100.00"),
            from_currency="USD",
            to_currency="USD",
            region="us-ca",
        )
    )

    assert tx.total_amount == Decimal("106.25")
    assert ca.total_amount == Decimal("108.25")


def test_fractional_amount_cache_isolation() -> None:
    """Amounts differing only in cents (100.00 vs 100.75) must produce distinct totals."""
    svc = BillingService()

    whole = svc.quote(
        QuoteRequest(
            account_id="acct_42",
            amount=Decimal("100.00"),
            from_currency="USD",
            to_currency="USD",
            region="us-ca",
        )
    )
    fractional = svc.quote(
        QuoteRequest(
            account_id="acct_42",
            amount=Decimal("100.75"),
            from_currency="USD",
            to_currency="USD",
            region="us-ca",
        )
    )

    assert whole.total_amount == Decimal("108.25")
    assert fractional.total_amount == Decimal("109.06")


def test_equivalent_canonical_requests_hit_cache_and_save_fx_lookup() -> None:
    """Canonical equivalents (' US-CA ', 100 vs 'us-ca', 100.00) must reuse the cache."""
    provider = RateProvider()
    svc = BillingService(rate_provider=provider, cache=QuoteCache(ttl_seconds=300.0))

    first = svc.quote(
        QuoteRequest(
            account_id="acct_99",
            amount="100",
            from_currency="usd",
            to_currency="eur",
            region=" US-CA ",
        )
    )
    second = svc.quote(
        QuoteRequest(
            account_id="acct_99",
            amount=Decimal("100.00"),
            from_currency="USD",
            to_currency="EUR",
            region="us-ca",
        )
    )

    assert first.cache_hit is False
    assert second.cache_hit is True
    assert first.total_amount == second.total_amount
    assert provider.lookup_calls == 1


def test_tax_exempt_request_does_not_collide_with_taxable_quote() -> None:
    svc = BillingService()
    taxable = svc.quote(
        QuoteRequest(
            account_id="acct_7",
            amount=Decimal("200.00"),
            from_currency="USD",
            to_currency="EUR",
            region="eu-de",
            tax_exempt=False,
        )
    )
    exempt = svc.quote(
        QuoteRequest(
            account_id="acct_7",
            amount=Decimal("200.00"),
            from_currency="USD",
            to_currency="EUR",
            region="eu-de",
            tax_exempt=True,
        )
    )
    assert taxable.tax_amount == Decimal("34.96")
    assert exempt.tax_amount == Decimal("0.00")
    assert exempt.total_amount == Decimal("184.00")


def test_fx_conversion_and_tier_isolation() -> None:
    svc = BillingService()
    std = svc.quote(
        QuoteRequest(
            account_id="acct_8",
            amount=Decimal("50.00"),
            from_currency="USD",
            to_currency="GBP",
            region="uk",
            tier="standard",
        )
    )
    ent = svc.quote(
        QuoteRequest(
            account_id="acct_8",
            amount=Decimal("50.00"),
            from_currency="USD",
            to_currency="GBP",
            region="uk",
            tier="enterprise",
        )
    )
    assert std.total_amount == Decimal("47.40")
    assert ent.cache_hit is False
    assert ent.total_amount == Decimal("47.40")
