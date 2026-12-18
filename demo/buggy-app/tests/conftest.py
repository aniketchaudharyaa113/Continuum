"""Shared pytest fixtures for billing_engine tests."""
from __future__ import annotations

import pytest

from billing_engine import PricingService
from billing_engine.cache import QuoteCache
from billing_engine.catalog import warm_quote_cache
from billing_engine.config import BillingConfig
from billing_engine.rates import RateProvider


class FakeClock:
    def __init__(self, initial: float = 1000.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def seeded_service(clock: FakeClock) -> PricingService:
    cfg = BillingConfig()
    provider = RateProvider(rounding_mode=cfg.default_rounding_mode)
    cache = QuoteCache(ttl_seconds=cfg.cache_ttl_seconds, clock=clock)
    svc = PricingService(config=cfg, rate_provider=provider, cache=cache)
    warm_quote_cache(svc)
    return svc
