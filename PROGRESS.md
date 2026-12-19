# Continuum Finalization Progress

## Phase 1 — Push Pending Commit (DONE)
- Secret scan passed (zero real matches); pushed `8286231` to `origin main`.

## Phase 2 — Benchmark & Follow-Up DNF/Reconciliation (DONE)
- Pinned model: `google/gemini-3.5-flash-lite` (4.3s multi-turn smoke test); Redesign #1 (`63ba9e3`, 5 code states validated).
- Inspected OpenCode exports for `control_r1_2` (`69` tool-call turns over `599.0s`) and `control_r1_3` (`76` tool-call turns over `599.0s`): both progressed normally until the 600s limit interrupted them; moved out of `runs/infra_failed/` into `runs/` tagged `status="dnf"` (`"did not finish within 600s"`).
- Ran 2 extra control trials (same model, 600s limit):
  - `control_r1_4`: finished (`3` attempts, `6.64` min, `18` logged / `17` unique files, `164,950` tokens) — **rewrote `tests/test_pricing.py` (`5.11->5.10`, `4.39->4.38`)** after a bogus `v3` edit in `models.py` (which caused `6` self-inflicted `dead_end_skip` events against its own note).
  - `control_r1_5`: `status="dnf"` (`did not finish within 600s (stalled 592s on turn 6)` after 5 quick turns; counted in `Trials`/`Completion` per instruction, excluded from finished medians).
- Prior `google/gemini-3.6-flash` 900s stalls (`control_off_1`, `control_off_2`) remain archived in `runs/infra_failed/`.
- Updated `measure.py`, `dashboard/app.py`, `dashboard/index.html`, and `tests/test_measure.py`:
  - Added `Completion` column (`2/5 finished` control vs `3/3 finished` memory ON) with medians/ranges over finished runs only.
  - Reconciled `Dead ends skipped` to count **explicit `dead_end_skip` events logged by `continuum guard` only** (`4 + 1 + 2 = 7` total; median `2`, range `1-4`) across `results.md`, dashboard, `README.md`, `DEMO_SCRIPT.md`, and `docs/demo.mp4`.
  - Restricted `collect_recorded_dead_ends` to learning runs so a control run isn't counted as re-attempting its own `DEAD_END`.

## Results (Verbatim Summary from `results.md`)
- `control, memory OFF`: `5` trials, **`2/5 finished`**, finished medians: `3.5 (range 3-4)` attempts, `5.38 (range 4.11-6.64)` min, `15 (range 12-18)` files read, `135255.5 (range 105561-164950)` tokens (`0/5` fixed `compliance.py`).
- `memory ON`: `3` trials, **`3/3 finished`**, medians: `2` attempts, `0.89 (range 0.57-3.88)` min, `6 (range 3-15)` files read, `64088 (range 36925-160303)` tokens, **`7` explicit `dead_end_skip` events (`4+1+2`, median `2`, range `1-4`)** (`3/3` fixed `compliance.py`).
- Headline: `1.5 fewer attempts (median), 4.49 minutes saved (median)` (finished runs only).

## Phase 4 & 5 — Docs, Live Dashboard Screenshots & Demo Video (IN PROGRESS)
- Refresh `docs/dashboard-overview.png`, `docs/dashboard-full.png`, live `measure.py` clip, and regenerate `docs/demo.mp4` (<= 3:00, 720p, <= 50 MB).
- Re-run tests, secret scan, commit, and push to `origin main`.
