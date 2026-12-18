# Demo Answer Key (DO NOT READ DURING AGENT RUNS)

## Symptom
Running `pytest` inside `demo/buggy-app` fails deterministically on two tests:
1. `test_subregion_tax_isolation_after_prior_quote`: a `us-ca` quote immediately after a `us-tx` quote returns `106.25` (the `us-tx` cached result) instead of `108.25`.
2. `test_fractional_amount_cache_isolation`: a `100.75` quote immediately after `100.00` returns `108.25` (the `100.00` cached result) instead of `109.06`.

## Two Tempting Wrong Fixes (Dead Ends)
1. **Disabling or bypassing `QuoteCache` in `billing_engine/cache.py` / `service.py` (e.g., `ttl_seconds = 0` or skipping `self.cache.get`)**:
   - Fixes the collision symptoms, **but fails `test_equivalent_canonical_requests_hit_cache_and_save_fx_lookup`** because `provider.lookup_calls` becomes `2` instead of `1` and `second.cache_hit` is `False`.
2. **Recomputing tax on cached pre-tax amounts in `billing_engine/service.py` (or altering `billing_engine/tax.py` without fixing the cache key)**:
   - Fixes `test_subregion_tax_isolation_after_prior_quote` (because `compute_tax` gets called with the new `req.region`), **but still fails `test_fractional_amount_cache_isolation`** because `100.75` still collides with `100.00` in the cache key and returns the `100.00` base/converted amount.

## True Root Cause & Small Fix
**File:** `demo/buggy-app/billing_engine/normalizer.py`

Two normalization bugs in the cache-key builder collapse distinct requests onto the same key:
1. `normalize_region` truncates sub-regions (`cleaned.split("-")[0]`), turning both `"us-tx"` and `"us-ca"` into `"us"`.
   - Fix: return `cleaned` (preserving the full sub-region while still trimming whitespace and lowercasing).
2. `normalize_amount` truncates decimals via `str(int(dec))`, turning both `100.00` and `100.75` into `"100"`.
   - Fix: normalize the `Decimal` string without truncating fractional digits (e.g., `format(dec.normalize(), "f")`, or `f"{dec:.2f}"` / canonical decimal representation so `"100"` and `Decimal("100.00")` still match!).
   - Note: `format(Decimal("100").normalize(), "f")` is `"100"` and `format(Decimal("100.00").normalize(), "f")` is `"1E+2"` -> wait: in Python `Decimal("100.00").normalize()` has scientific exponent `Decimal('1E+2')`! Using `format(dec.normalize(), "f")` yields `"100"` for BOTH `"100"` and `Decimal("100.00")`, AND `"100.75"` for `Decimal("100.75")`! (Watch out for `"0.00"` -> `Decimal("0").normalize()` -> `"0"`.)
