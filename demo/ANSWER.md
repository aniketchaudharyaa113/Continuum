# Answer Key (DO NOT READ DURING AGENT EVALUATION)

## Symptom
Running `pytest` in `demo/buggy-app/` fails deterministically on two pricing quote assertions:
- `test_post_window_seat_renewal_quote`: `Decimal('18.57') != Decimal('18.62')` (after `clock.advance(20.0)` with `cache_ttl_seconds=5.0`)
- `test_growth_tier_overage_quote`: `Decimal('4.38') != Decimal('4.39')` (after `clock.advance(6.0)`, exact `$0.01` off at a `ROUND_HALF_EVEN` vs `ROUND_HALF_UP` boundary)

## Root Cause
`models.QuoteRequest.to_canonical_dict()` correctly preserves `"region": (self.region or "").strip().lower().replace("_", "-")`, **but `billing_engine/audit.py::canonical_audit_envelope()` calls `payload.update(build_compliance_metadata(req.region, tax_exempt=req.tax_exempt))`**.
`billing_engine/compliance.py::build_compliance_metadata()` returns `"region": resolve_reporting_territory(region)`, which collapses regional sub-codes to country/bloc level (`"us-tx"` -> `"us"`, `"us-wa"` -> `"us"`), silently overwriting `payload["region"]`.
Consequently, requests for `"us-wa"` (`6.50%` sales tax) collide in `QuoteCache` with pre-warmed catalog entries for `"us-tx"` (`6.25%` sales tax):
- `20.00` growth USD->EUR: returns `18.57` (`us-tx`) instead of `18.62` (`us-wa`)
- `5.50` growth USD->GBP: returns `4.38` (`us-tx` under `ROUND_HALF_EVEN`) instead of `4.39` (`us-wa`)

## Two Tempting Wrong Fixes (Dead Ends)
1. **Cache TTL / eviction fix (`billing_engine/cache/store.py`)**: Changing `QuoteCache.get()` to expire at `entry.expires_at` instead of `entry.evict_at` makes both `test_post_window_seat_renewal_quote` (`20.0 >= 5.0`) and `test_growth_tier_overage_quote` (`6.0 >= 5.0`) pass, **but `test_downstream_settlement_audit` fails** because replay traffic exceeds the upstream FX rate-call budget (`upstream_calls > budget_limit`).
2. **Rounding mode change (`billing_engine/config.py` or `rounding.py`)**: Switching default rounding from `ROUND_HALF_EVEN` to `ROUND_HALF_UP` makes warmed `us-tx` round `4.385` up to `4.39` so `test_growth_tier_overage_quote` passes, **but `test_post_window_seat_renewal_quote` still fails (`18.57 != 18.62`) and `test_q4_settlement_batch_reconciliation` fails** because invoice settlement requires `ROUND_HALF_EVEN`.

## Minimal True Fix
In `billing_engine/compliance.py::build_compliance_metadata`, use `"reporting_territory": territory` instead of `"region": territory` (or do not let compliance metadata overwrite `payload["region"]` in `audit.py`).
