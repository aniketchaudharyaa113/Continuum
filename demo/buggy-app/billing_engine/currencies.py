"""ISO-4217 currency definitions, localization, minor-unit math, and formatting."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Dict, Iterable, List, Tuple

from .models import AmountInput


@dataclass(frozen=True)
class CurrencySpec:
    code: str
    numeric_code: str
    minor_units: int
    symbol: str
    thousands_sep: str = ","
    decimal_sep: str = "."
    default_rounding: str = "ROUND_HALF_EVEN"


CURRENCIES: Dict[str, CurrencySpec] = {
    "USD": CurrencySpec("USD", "840", 2, "$"),
    "EUR": CurrencySpec("EUR", "978", 2, "€", thousands_sep=".", decimal_sep=","),
    "GBP": CurrencySpec("GBP", "826", 2, "£"),
    "CAD": CurrencySpec("CAD", "124", 2, "CA$"),
    "AUD": CurrencySpec("AUD", "036", 2, "A$"),
    "CHF": CurrencySpec("CHF", "756", 2, "CHF", thousands_sep="'"),
    "SEK": CurrencySpec("SEK", "752", 2, "kr", thousands_sep=" ", decimal_sep=","),
    "NOK": CurrencySpec("NOK", "578", 2, "kr", thousands_sep=" ", decimal_sep=","),
    "DKK": CurrencySpec("DKK", "208", 2, "kr", thousands_sep=".", decimal_sep=","),
    "SGD": CurrencySpec("SGD", "702", 2, "S$"),
    "INR": CurrencySpec("INR", "356", 2, "₹"),
    "BRL": CurrencySpec("BRL", "986", 2, "R$", thousands_sep=".", decimal_sep=","),
    "MXN": CurrencySpec("MXN", "484", 2, "MX$"),
    "JPY": CurrencySpec("JPY", "392", 0, "¥"),
    "KRW": CurrencySpec("KRW", "410", 0, "₩"),
}


def list_supported_currencies() -> List[str]:
    """Return sorted ISO-4217 currency codes enabled for billing."""
    return sorted(CURRENCIES.keys())


def is_zero_decimal_currency(code: str) -> bool:
    """Return True when the currency has no fractional minor units (e.g., JPY, KRW)."""
    return get_currency_spec(code).minor_units == 0


def get_currency_spec(code: str) -> CurrencySpec:
    normalized = (code or "").strip().upper()
    if normalized not in CURRENCIES:
        raise ValueError(f"Unsupported currency code: {code!r}")
    return CURRENCIES[normalized]


def currency_quantum(code: str) -> Decimal:
    """Return the smallest legal settlement quantum for ``code``."""
    spec = get_currency_spec(code)
    return Decimal("1") if spec.minor_units == 0 else Decimal("10") ** (-spec.minor_units)


def to_minor_units(amount: AmountInput, currency: str) -> int:
    """Convert a major-unit monetary amount to integer minor units (e.g., cents)."""
    scale = Decimal(10) ** get_currency_spec(currency).minor_units
    dec = Decimal(str(amount))
    return int((dec * scale).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def from_minor_units(minor: int, currency: str) -> Decimal:
    """Convert integer minor units back to an exact Decimal amount."""
    spec = get_currency_spec(currency)
    scale = currency_quantum(currency)
    return (Decimal(minor) * scale).quantize(scale, rounding=ROUND_HALF_EVEN)


def sum_currency_amounts(amounts: Iterable[AmountInput], currency: str) -> Decimal:
    """Sum mixed numeric inputs accurately quantized to currency minor units."""
    quantum = currency_quantum(currency)
    total = sum((Decimal(str(x)) for x in amounts), Decimal("0"))
    return total.quantize(quantum, rounding=ROUND_HALF_EVEN)


def format_money(amount: AmountInput, currency: str, *, localized: bool = False) -> str:
    """Format a monetary amount with its currency symbol and native precision."""
    spec = get_currency_spec(currency)
    rounded = Decimal(str(amount)).quantize(currency_quantum(currency), rounding=ROUND_HALF_EVEN)
    formatted = f"{rounded:,.{spec.minor_units}f}"
    if localized and (spec.thousands_sep != "," or spec.decimal_sep != "."):
        formatted = (
            formatted.replace(",", "__THOUSANDS__")
            .replace(".", spec.decimal_sep)
            .replace("__THOUSANDS__", spec.thousands_sep)
        )
    return f"{spec.symbol}{formatted}"


def split_region_code(region: str) -> Tuple[str, str]:
    cleaned = (region or "").strip().lower().replace("_", "-")
    primary, _, sub = cleaned.partition("-")
    return primary, sub


def extract_country_code(region: str) -> str:
    """Return the primary territory code from an ISO-3166-2 region string."""
    primary, _ = split_region_code(region)
    return primary
