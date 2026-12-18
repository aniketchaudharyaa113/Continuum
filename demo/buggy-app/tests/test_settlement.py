"""Settlement reconciliation and downstream service compliance tests."""
from __future__ import annotations

from decimal import Decimal

from billing_engine import PricingService
from billing_engine.cache import QuoteCache
from billing_engine.compliance import check_jurisdiction_compliance
from billing_engine.config import BillingConfig
from billing_engine.rates import RateProvider
from billing_engine.rounding import allocate_remainder
from billing_engine.settlement import run_ledger_audit, verify_q4_settlement_batch


def test_q4_settlement_batch_reconciliation() -> None:
    svc = PricingService()
    batch = verify_q4_settlement_batch(service=svc)
    assert batch.gross_amount == Decimal("256.18")
    assert batch.platform_fee == Decimal("3.84")
    assert batch.net_amount == Decimal("252.34")
    assert allocate_remainder(Decimal("10.00"), [Decimal("1"), Decimal("2")], "USD") == [
        Decimal("3.33"),
        Decimal("6.67"),
    ]
    assert check_jurisdiction_compliance("eu-de").requires_vat_id is True


def test_downstream_settlement_audit(clock) -> None:
    cfg = BillingConfig()
    provider = RateProvider(rounding_mode=cfg.default_rounding_mode)
    cache = QuoteCache(ttl_seconds=cfg.cache_ttl_seconds, clock=clock)
    svc = PricingService(config=cfg, rate_provider=provider, cache=cache)
    report = run_ledger_audit(svc, provider, clock)
    assert report.replayed_consistent is True
    assert report.upstream_calls <= report.budget_limit
    assert report.batch_net == Decimal("252.34")
