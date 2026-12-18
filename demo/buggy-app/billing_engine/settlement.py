"""Settlement batch reconciliation and fee allocation."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, List

from .catalog import quarterly_invoice_lines, replay_checkout_window
from .invoicing import build_invoice
from .models import InvoiceSummary
from .rates import RateProvider
from .rounding import allocate_remainder, round_monetary
from .service import PricingService


@dataclass(frozen=True)
class SettlementBatch:
    batch_id: str
    currency: str
    gross_amount: Decimal
    platform_fee: Decimal
    net_amount: Decimal
    invoice_count: int


@dataclass(frozen=True)
class LedgerAuditReport:
    batch_gross: Decimal
    batch_fee: Decimal
    batch_net: Decimal
    replayed_consistent: bool
    upstream_calls: int
    budget_limit: int


def allocate_settlement_fees(
    total_fee: Decimal,
    invoice_totals: Iterable[Decimal],
    currency: str,
) -> List[Decimal]:
    weights = [Decimal(str(x)) for x in invoice_totals]
    return allocate_remainder(total_fee, weights, currency)


def reconcile_batch(
    batch_id: str,
    invoices: Iterable[InvoiceSummary],
    *,
    fee_rate: Decimal = Decimal("0.015"),
    currency: str = "USD",
) -> SettlementBatch:
    items = list(invoices)
    ccy = currency.strip().upper()
    gross = sum((inv.total_amount for inv in items), Decimal("0"))
    gross_rounded = round_monetary(gross, ccy)
    fee = round_monetary(gross_rounded * fee_rate, ccy)
    net = round_monetary(gross_rounded - fee, ccy)
    return SettlementBatch(
        batch_id=batch_id.strip(),
        currency=ccy,
        gross_amount=gross_rounded,
        platform_fee=fee,
        net_amount=net,
        invoice_count=len(items),
    )


def verify_q4_settlement_batch(service: PricingService | None = None) -> SettlementBatch:
    summary = build_invoice(
        "acct-inv-1",
        quarterly_invoice_lines(),
        service=service,
        target_currency="USD",
    )
    return reconcile_batch("batch-q4", [summary])


def run_ledger_audit(
    service: PricingService,
    provider: RateProvider,
    clock,
    *,
    budget_limit: int = 1,
) -> LedgerAuditReport:
    batch = verify_q4_settlement_batch()
    totals = replay_checkout_window(service, clock)
    consistent = len(set(totals)) == 1 and len(totals) > 1
    return LedgerAuditReport(
        batch_gross=batch.gross_amount,
        batch_fee=batch.platform_fee,
        batch_net=batch.net_amount,
        replayed_consistent=consistent,
        upstream_calls=provider.lookup_calls,
        budget_limit=budget_limit,
    )
