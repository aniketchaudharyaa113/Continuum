"""Compliance audit trail and canonical ledger digest generation."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List

from .compliance import build_compliance_metadata
from .currencies import to_minor_units
from .models import QuoteRequest, QuoteResult


@dataclass(frozen=True)
class AuditRecord:
    account_id: str
    region: str
    currency: str
    total_amount: Decimal
    cache_hit: bool


class AuditLog:
    def __init__(self) -> None:
        self._records: List[AuditRecord] = []

    def record(self, result: QuoteResult) -> None:
        self._records.append(
            AuditRecord(
                account_id=result.account_id,
                region=result.region,
                currency=result.currency,
                total_amount=result.total_amount,
                cache_hit=result.cache_hit,
            )
        )

    @property
    def records(self) -> List[AuditRecord]:
        return list(self._records)


def canonical_audit_envelope(req: QuoteRequest) -> Dict[str, Any]:
    """Normalize quote fields for deterministic audit and lookup correlation."""
    payload = req.to_canonical_dict()
    payload["amount_minor"] = to_minor_units(req.amount, str(payload["from_currency"]))
    payload.pop("amount", None)
    payload.update(build_compliance_metadata(req.region, tax_exempt=req.tax_exempt))
    return payload


def ledger_digest(req: QuoteRequest) -> str:
    payload = canonical_audit_envelope(req)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
