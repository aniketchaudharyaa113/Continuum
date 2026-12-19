# Continuum Benchmark Results

All metrics below are computed automatically by [measure.py](file:///home/aniket/december/measure.py) from `runs/*.jsonl` (no fabricated or estimated metrics).

## A/B Summary (Same Agent & Model, Median and Range)

| Agent | Model | Condition | Trials | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opencode | google/gemini-3.5-flash-lite | control, memory OFF | 1 | 4 | 4.11 | 0 | 0 | 12 | 105561 |
| opencode | google/gemini-3.5-flash-lite | memory ON | 3 | 2 | 0.89 (range 0.57-3.88) | 0 | 2 (range 2-4) | 6 (range 3-15) | 64088 (range 36925-160303) |

**Headline (opencode):** 2 fewer attempts (median), 3.22 minutes saved (median)

## Learning Run (Agent A, Empty Space -> Populates `team_continuum`)

| Run ID | Agent | Label | Space | Test runs to green | Wall-clock min | Total test runs | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | learning run | team_continuum | 4 | 0.79 | 4 | not measured | not measured |

## Per-Trial Ledger Breakdown

| Run ID | Agent | Model | Condition | Space | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | - | learning run | team_continuum | 4 | 0.79 | 0 | 0 | not measured | not measured |
| control_r1_1 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_1 | 4 | 4.11 | 0 | 0 | 12 | 105561 |
| memory_on_1 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.89 | 0 | 4 | 6 | 64088 |
| memory_on_2 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.57 | 0 | 2 | 3 | 36925 |
| memory_on_3 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 3.88 | 0 | 2 | 15 | 160303 |
