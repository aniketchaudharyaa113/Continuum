# Continuum Benchmark Results

All metrics below are computed automatically by [measure.py](file:///home/aniket/december/measure.py) from `runs/*.jsonl` (no fabricated or estimated metrics).

## A/B Summary (Same Agent & Model, Median and Range)

| Agent | Model | Condition | Trials | Completion | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opencode | google/gemini-3.5-flash-lite | control, memory OFF | 5 | 2/5 finished | 3.5 (range 3-4) | 5.38 (range 4.11-6.64) | 0 | 3 (range 0-6) | 15 (range 12-18) | 135255.5 (range 105561-164950) |
| opencode | google/gemini-3.5-flash-lite | memory ON | 3 | 3/3 finished | 2 | 0.89 (range 0.57-3.88) | 0 | 2 (range 1-4) | 6 (range 3-15) | 64088 (range 36925-160303) |

**Headline (opencode):** 1.5 fewer attempts (median), 4.49 minutes saved (median)

_Medians and ranges are computed over finished runs only; runs that did not finish within 600s (DNF) are included in `Trials` and `Completion`. `Dead ends skipped` counts explicit `dead_end_skip` events logged by `continuum guard` before an edit (memory ON total: 7 = 4+1+2)._

## Learning Run (Agent A, Empty Space -> Populates `team_continuum`)

| Run ID | Agent | Label | Space | Test runs to green | Wall-clock min | Total test runs | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | learning run | team_continuum | 4 | 0.79 | 4 | not measured | not measured |

## Per-Trial Ledger Breakdown

| Run ID | Agent | Model | Condition | Space | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | - | learning run | team_continuum | 4 | 0.79 | 0 | 0 | not measured | not measured |
| control_r1_1 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_1 | 4 | 4.11 | 0 | 0 | 12 | 105561 |
| control_r1_2 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_2 | did not finish within 600s | 10.01 | 0 | 0 | 16 | 184838 |
| control_r1_3 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_3 | did not finish within 600s | 10.01 | 0 | 0 | 34 | 247536 |
| memory_on_1 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.89 | 0 | 4 | 6 | 64088 |
| memory_on_2 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.57 | 0 | 1 | 3 | 36925 |
| memory_on_3 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 3.88 | 0 | 2 | 15 | 160303 |
| control_r1_4 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_4 | 3 | 6.64 | 0 | 6 | 18 | 164950 |
| control_r1_5 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_5 | did not finish within 600s (stalled 592s on turn 6) | 10.01 | 0 | 0 | 2 | 20092 |
