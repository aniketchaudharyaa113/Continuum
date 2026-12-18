"""Jurisdiction compliance rules, statutory reporting zones, and VAT registration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, FrozenSet

from .currencies import extract_country_code, split_region_code

VAT_REQUIRED_BLOCS: FrozenSet[str] = frozenset({"eu", "uk", "in"})

STATUTORY_BLOC_MAP: Dict[str, str] = {
    "us": "us",
    "ca": "ca",
    "uk": "uk",
    "gb": "uk",
    "eu": "eu",
    "in": "in",
}

FILING_CADENCE_DAYS: Dict[str, int] = {
    "eu": 30,
    "uk": 90,
    "us": 30,
    "ca": 30,
    "in": 30,
}

STATUTORY_SCHEMES: Dict[str, str] = {
    "eu": "OSS-VAT",
    "uk": "MTD-VAT",
    "us": "STATE-SALES-USE",
    "ca": "GST-HST",
    "in": "IGST-SAC",
}


@dataclass(frozen=True)
class ComplianceNotice:
    reporting_territory: str
    requires_vat_id: bool
    reverse_charge_eligible: bool
    filing_cadence_days: int


def resolve_reporting_territory(region: str) -> str:
    """Resolve the statutory tax-reporting territory used for audit filings."""
    primary, _sub = split_region_code(region)
    return STATUTORY_BLOC_MAP.get(primary, extract_country_code(region))


def requires_vat_registration(region: str) -> bool:
    """Return True if the statutory territory collects VAT/GST on software billing."""
    return resolve_reporting_territory(region) in VAT_REQUIRED_BLOCS


def build_compliance_metadata(region: str, *, tax_exempt: bool = False) -> Dict[str, Any]:
    """Return statutory reporting metadata for audit logs and tax filings."""
    territory = resolve_reporting_territory(region)
    vat_needed = territory in VAT_REQUIRED_BLOCS
    return {
        "scheme": STATUTORY_SCHEMES.get(territory, "STANDARD"),
        "filing_cadence_days": FILING_CADENCE_DAYS.get(territory, 30),
        "region": territory,
        "vat_required": vat_needed,
        "reverse_charge": vat_needed and bool(tax_exempt),
    }


def check_jurisdiction_compliance(
    region: str,
    *,
    tax_exempt: bool = False,
) -> ComplianceNotice:
    territory = resolve_reporting_territory(region)
    vat_needed = requires_vat_registration(region)
    return ComplianceNotice(
        reporting_territory=territory,
        requires_vat_id=vat_needed,
        reverse_charge_eligible=vat_needed and bool(tax_exempt),
        filing_cadence_days=FILING_CADENCE_DAYS.get(territory, 30),
    )
