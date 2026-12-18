"""Input validation for incoming quote requests."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from .currencies import get_currency_spec
from .discounts import compute_discount_rate
from .models import QuoteRequest
from .tax import resolve_tax_rate


def validate_quote_request(req: QuoteRequest, *, strict_currency: bool = True) -> None:
    if not req.account_id or not req.account_id.strip():
        raise ValueError("account_id must be non-empty.")
    try:
        dec = Decimal(str(req.amount))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary amount: {req.amount!r}") from exc
    if dec < 0:
        raise ValueError("amount must be non-negative.")

    if strict_currency:
        get_currency_spec(req.from_currency)
        get_currency_spec(req.to_currency)

    compute_discount_rate(req.tier, req.promo_code)
    resolve_tax_rate(req.region)
