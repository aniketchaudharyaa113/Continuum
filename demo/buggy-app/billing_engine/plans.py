"""Enterprise plan schedule and startup quote catalog."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Tuple

from .models import QuoteRequest


@dataclass(frozen=True)
class CatalogPlan:
    sku: str
    account_id: str
    unit_rate: Decimal
    units: int
    from_currency: str
    to_currency: str
    region: str
    tier: str = "starter"
    promo_code: str = ""
    tax_exempt: bool = False

    @property
    def schedule_amount(self) -> Decimal:
        return (self.unit_rate * Decimal(self.units)).quantize(Decimal("0.01"))


ENTERPRISE_CATALOG: Tuple[CatalogPlan, ...] = (
    CatalogPlan(
        sku="plan-starter-eu",
        account_id="acct-acme",
        unit_rate=Decimal("25.00"),
        units=4,
        from_currency="USD",
        to_currency="EUR",
        region="eu-de",
    ),
    CatalogPlan(
        sku="addon-seat-tx",
        account_id="acct-acme",
        unit_rate=Decimal("10.00"),
        units=2,
        from_currency="USD",
        to_currency="EUR",
        region="us-tx",
        tier="growth",
    ),
    CatalogPlan(
        sku="overage-us-tx",
        account_id="acct-global",
        unit_rate=Decimal("2.75"),
        units=2,
        from_currency="USD",
        to_currency="GBP",
        region="us-tx",
        tier="growth",
    ),
    CatalogPlan(
        sku="plan-growth-uk",
        account_id="acct-global",
        unit_rate=Decimal("50.00"),
        units=5,
        from_currency="USD",
        to_currency="GBP",
        region="uk",
        tier="growth",
    ),
    CatalogPlan(
        sku="plan-intl-ny",
        account_id="acct-north",
        unit_rate=Decimal("15.00"),
        units=5,
        from_currency="USD",
        to_currency="CAD",
        region="us-ny",
        tier="growth",
    ),
    CatalogPlan(
        sku="plan-apac-jp",
        account_id="acct-tokyo",
        unit_rate=Decimal("20.00"),
        units=2,
        from_currency="USD",
        to_currency="JPY",
        region="us-ca",
        tier="starter",
    ),
    CatalogPlan(
        sku="addon-compliance-nl",
        account_id="acct-euro",
        unit_rate=Decimal("12.25"),
        units=4,
        from_currency="USD",
        to_currency="EUR",
        region="eu-nl",
        tier="growth",
    ),
    CatalogPlan(
        sku="addon-edge-in",
        account_id="acct-apac",
        unit_rate=Decimal("9.10"),
        units=5,
        from_currency="USD",
        to_currency="INR",
        region="in",
        tier="starter",
    ),
)


def catalog_warmup_requests() -> Tuple[QuoteRequest, ...]:
    """Expand static catalog schedules into baseline QuoteRequest instances."""
    return tuple(
        QuoteRequest(
            account_id=plan.account_id,
            amount=plan.schedule_amount,
            from_currency=plan.from_currency,
            to_currency=plan.to_currency,
            region=plan.region,
            tier=plan.tier,
            tax_exempt=plan.tax_exempt,
            promo_code=plan.promo_code,
        )
        for plan in ENTERPRISE_CATALOG
    )
