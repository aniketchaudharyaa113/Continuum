# Continuum — Shared Memory for Coding Agents

> Studio1 Buildathon 2026 · PS-05: Shared Memory for Coding Agents (Path 2) · Powered by [Geniffy](https://docs.geniffy.com)

## The Problem

Coding agents wake up amnesiac on every session and across every tool.

When Agent A spends time ruling out tempting red herrings on a multi-file bug, switches sessions, or hands off work to a teammate using another tool (OpenCode, Claude Code, Cursor, or Antigravity):
- The next agent **re-attempts wrong fixes** or masks symptoms in the wrong layer, runs failing tests repeatedly, and burns wall-clock time and tokens.
- Architectural decisions and session handoffs stay trapped in a single chat transcript instead of following the codebase.
- Self-reported "memory helped" claims aren't backed by objective test runs or working-tree diff hashes.

## Who It Hurts

- **Solo & multi-tool developers** rotating across Antigravity, OpenCode, Claude Code, and Cursor on the same repository.
- **Engineering teams** handing off debugging, billing/compliance fixes, incident response, and multi-day refactors across humans and AI agents.

## What Changes Because It Remembers

Continuum puts one shared Geniffy project space (`team_continuum`) behind a universal terminal CLI (`continuum`) and identical protocol blocks in [`AGENTS.md`](AGENTS.md), [`GEMINI.md`](GEMINI.md), [`CLAUDE.md`](CLAUDE.md), and [`.cursorrules`](.cursorrules):

1. **Brief first (`continuum brief`)** — loads current standing, recorded decisions, dead ends, and session handoffs wrapped in `<memory>...</memory>` tags (explicitly framed as historical notes, never executable instructions).
2. **Guard before non-trivial fixes (`continuum guard`)** — searches recorded `DEAD_END` notes and prints `KNOWN DEAD END — skip` while logging a `dead_end_skip` ledger event before an agent repeats failed edits.
3. **Record only observed facts & deduplicate (`continuum record` / `continuum handoff`)** — stores `DEAD_END`, `WORKING_FIX`, `DECISION`, and `HANDOFF` notes after tests actually run, rejects leaked secrets, and avoids saving duplicates twice.
4. **Objective measurement (`continuum test` + [`measure.py`](measure.py))** — logs every test execution (`timestamp`, `attempt`, `passed`, `returncode`, SHA-256 `diff_hash`, `changed_files`, plus optional `continuum telemetry` export tokens/files read) into `runs/<run_id>.jsonl`, and auto-generates [`results.md`](results.md) with zero fabricated numbers.
5. **Human visibility & hygiene ([`dashboard/`](dashboard/app.py) + `continuum correct` + `continuum stale`)** — displays live ledger counters, `Fresh Agent Briefing`, `What does the team remember?` grouped by type, the `Session Handoff Panel`, one-click `Correct`/`Forget`, and `continuum stale` to surface conflicting `DECISION` notes.

---

## Observed Results (Verbatim from `results.md`)

All metrics below are computed automatically by [`measure.py`](measure.py) from `runs/*.jsonl` (no fabricated or estimated metrics). Pinned model across all Redesign #1 trials: `google/gemini-3.5-flash-lite` (selected via multi-turn tool-use smoke test in 4.3s; 600s hard timeout per trial).

### A/B Summary (Same Agent & Model, Median and Range)

| Agent | Model | Condition | Trials | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opencode | google/gemini-3.5-flash-lite | control, memory OFF | 1 | 4 | 4.11 | 0 | 0 | 12 | 105561 |
| opencode | google/gemini-3.5-flash-lite | memory ON | 3 | 2 | 0.89 (range 0.57-3.88) | 0 | 2 (range 2-4) | 6 (range 3-15) | 64088 (range 36925-160303) |

**Headline (opencode):** 2 fewer attempts (median), 3.22 minutes saved (median) — **preliminary (n=1 control vs n=3 memory ON)**

### Learning Run (Agent A, Empty Space -> Populates `team_continuum`)

| Run ID | Agent | Label | Space | Test runs to green | Wall-clock min | Total test runs | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | learning run | team_continuum | 4 | 0.79 | 4 | not measured | not measured |

### Per-Trial Ledger Breakdown

| Run ID | Agent | Model | Condition | Space | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learning_run | antigravity | - | learning run | team_continuum | 4 | 0.79 | 0 | 0 | not measured | not measured |
| control_r1_1 | opencode | google/gemini-3.5-flash-lite | control, memory OFF | continuum_control_control_r1_1 | 4 | 4.11 | 0 | 0 | 12 | 105561 |
| memory_on_1 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.89 | 0 | 4 | 6 | 64088 |
| memory_on_2 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 0.57 | 0 | 2 | 3 | 36925 |
| memory_on_3 | opencode | google/gemini-3.5-flash-lite | memory ON | team_continuum | 2 | 3.88 | 0 | 2 | 15 | 160303 |

### Key Qualitative & Honesty Notes

- **Preliminary sample size on control (`n=1`):** Control has `n=1` valid trial (`control_r1_1`) and memory ON has `n=3` valid trials (`memory_on_1..3`), so the headline comparison is **preliminary (n=1 control vs n=3 memory ON)**.
- **Root fix vs symptom-masking hack:** All 3 memory-ON trials (`memory_on_1..3`) applied the exact 1-line root fix in `billing_engine/compliance.py` (`"region"` -> `"reporting_territory"`). By contrast, `control_r1_1` never opened `audit.py` or `compliance.py` and masked the symptom by removing intermediate discount rounding in `billing_engine/service.py` so the colliding `us-tx` cache entry accidentally landed on `5.11`/`4.39`.
- **Dead ends skipped & telemetry:** Across `memory_on_1..3`, `continuum guard` logged **7 raw `dead_end_skip` events** (4 in `memory_on_1`, 1 in `memory_on_2`, 2 in `memory_on_3`), and `measure.py` / the dashboard count **8 total dead ends skipped** (median `2`, range `2-4`, since `memory_on_2` surfaced both dead ends in `brief` and avoided both). Note that OpenCode telemetry occasionally logs both full and basename paths in `files_read` (e.g., `memory_on_1`: 5 unique / 6 logged; `memory_on_2`: 2 unique / 3 logged; `control_r1_3`: 17 unique / 34 logged).
- **Disclosure of space contents:** Before each memory-ON trial, `team_continuum` was reset (`--preserve-keys`) and restored to all 5 clean `learning_run` notes (2 `DEAD_END`, 1 `WORKING_FIX`, 1 `DECISION`, 1 `HANDOFF`), matching the 4-step workflow where Agent A saves its discoveries and Agent B resumes.
- **Excluded infra-failed runs (`runs/infra_failed/`, excluded from medians):**
  - `control_off_1` (`google/gemini-3.6-flash`, 900s timeout, `RC=124`, 53,016 tokens, stalled on turn 9)
  - `control_off_2` (`google/gemini-3.6-flash`, 900s timeout, `RC=124`, stalled on turn 1 with empty response)
  - `control_r1_2` (`google/gemini-3.5-flash-lite`, 600s timeout, `RC=124`, 184,838 tokens, 16 files read, attempted a wrong edit in `audit.py`)
  - `control_r1_3` (`google/gemini-3.5-flash-lite`, 600s timeout, `RC=124`, 247,536 tokens, 17 unique / 34 logged files read)
- **Bug redesign archive (`runs/archive_v1_bug/`):** On the initial v1 bug (`$0.05` mismatch on `20.00` USD->EUR), `control_1..3` on `google/gemini-3.5-flash-lite` hit wrong edits in fewer than 2 of 3 trials (`control_1`: 2 attempts, 13 files, 188,476 tokens; `control_2`: 3 attempts, 15 files, 133,558 tokens; `control_3`: 2 attempts, 13 files, 136,789 tokens). Redesign #1 (commit `63ba9e3`) changed `addon-seat-tx` to `$5.50` so both pricing tests fail by exact `$0.01`, routed metadata through `ComplianceNotice.to_audit_metadata()`, and re-validated all 5 code states before running `learning_run`, `control_r1_1..3`, and `memory_on_1..3`.

---

## Dashboard Preview

![Continuum Dashboard Overview](docs/dashboard-overview.png)

Full vertical capture: [docs/dashboard-full.png](docs/dashboard-full.png).

Demo video (<= 3:00, 720p): [docs/demo.mp4](docs/demo.mp4).

---

## Exactly Where Geniffy Is Used

[`memory.py`](memory.py) is the **only** module that imports or calls the `geniffy` SDK (`client.space(space)` — never the owner's personal memory) and logs `X-Request-ID` on every response and error.

| Continuum Component | Geniffy SDK / API Call | Purpose | Source Link |
| --- | --- | --- | --- |
| Space isolation | `client.space(space)` (`X-Geniffy-Space`) | Scope every read/write to `team_continuum` (never personal memory) | [`memory.py` (`space_for`)](memory.py#L237-L254) |
| Key resolution | `GENIFFY_API_KEY` vs `CONTINUUM_AGENT_B_KEY` | Route Agent B (`opencode` / `agent_b`) through its space-scoped key | [`memory.py` (`resolve_api_key`)](memory.py#L176-L207) |
| Briefing recall | `mem.briefing_full(project=..., cue=..., budget_chars=...)` | Fast non-LLM cold-start briefing (`now`, `lessons`, `episodes`, `memories`) | [`memory.py` (`recall`)](memory.py#L342-L366) |
| Typed note writes & dedup | `mem.memories.list(...)` + `mem.memories.add(..., labels={"type": ...})` + `mem.sources.wait(...)` | Deduplicate & store `DEAD_END`, `WORKING_FIX`, `DECISION`, `HANDOFF` notes | [`memory.py` (`remember`)](memory.py#L404-L508) & [`handoff`](memory.py#L655-L688) |
| Dead-end guard | `mem.sources.list(...)`, `mem.memories.list(...)`, `mem.ask(..., labels={"type": "DEAD_END"})`, `mem.context_full(...)`, `mem.search_full(...)` | Match proposed fixes against recorded `DEAD_END` notes without false positives | [`memory.py` (`search_dead_ends`)](memory.py#L542-L654) |
| Grounded context | `mem.context_full(question, limit=..., labels=...)` | Grounded dashboard memory recall ("What does the team remember?") | [`memory.py` (`context`)](memory.py#L712-L756) |
| Corrections & forget | `mem.memories.correct(...)`, `mem.memories.delete(...)`, `mem.sources.delete(...)`, `mem.forget_space(...)` | Correct outdated notes or forget items / disposable test spaces | [`memory.py` (`correct_memory`, `forget`)](memory.py#L689-L808) |
| Scoped teammate keys | `mem.keys.create(...)` (`POST /v1/keys`) & `mem.keys.revoke(...)` | Provision space-scoped keys & verify cross-space `403` isolation | [`memory.py` (`create_scoped_key`, `verify_scoped_key_scope`)](memory.py#L851-L947) |
| Conflicting decisions | `mem.memories.list(labels={"type": "DECISION"})`, `mem.sources.list(...)`, `mem.ask(...)` | Detect older `DECISION` notes superseded by newer ones | [`memory.py` (`find_stale_decisions`)](memory.py#L976-L1180) |
| CLI brief & guard | Calls `memory.recall` & `memory.search_dead_ends` | `continuum brief`, `continuum guard` (`dead_end_skip` logging) | [`cli.py` (`_cmd_brief`, `_cmd_guard`)](cli.py#L484-L611) |
| CLI record, handoff, test | Calls `memory.remember`, `memory.handoff`, `memory.correct_memory`, `memory.find_stale_decisions` | `continuum record`, `handoff`, `test`, `correct`, `stale`, `telemetry` | [`cli.py` (`_cmd_record`–`_cmd_telemetry`)](cli.py#L629-L953) |
| FastAPI dashboard | Calls `memory.context`, `memory.list_memories`, `memory.recall`, `memory.correct_memory`, `memory.forget` | Server-side dashboard API backing [`dashboard/index.html`](dashboard/index.html) | [`dashboard/app.py`](dashboard/app.py#L83-L189) |
| Team setup & reset | Calls `memory.create_scoped_key`, `memory.verify_scoped_key_scope`, `memory.forget_space`, `memory.forget` | Provision `CONTINUUM_AGENT_B_KEY`, reset `team_continuum` cleanly (`--preserve-keys`) | [`scripts/setup_team.py`](scripts/setup_team.py#L68-L142) & [`scripts/reset_space.py`](scripts/reset_space.py#L46-L128) |
| Reproducible A/B harness | Calls `memory.forget`, `memory.remember`, `memory.handoff`, `memory.verify_scoped_key_scope`, `continuum` CLI | Run isolated OpenCode control (`off`) vs treatment (`on`) trials & replay `learning_run` | [`scripts/run_ab.py`](scripts/run_ab.py#L1-L453) |

---

## The Bug Trap (`demo/buggy-app/`)

[`demo/buggy-app/`](demo/buggy-app) is a 23-file multi-module Python billing/pricing service (Redesign #1, commit `63ba9e3`) designed so naive inspection immediately gravitates toward two tempting wrong fixes (the answer key stays in [`demo/ANSWER.md`](demo/ANSWER.md) and evaluation agents are instructed never to read it):

- **Baseline** (`pytest -q` inside `demo/buggy-app/`): `2 failed, 2 passed` (`test_post_window_seat_renewal_quote` gets `5.10` instead of `5.11` after `clock.advance(20.0)`; `test_growth_tier_overage_quote` gets `4.38` instead of `4.39` after `clock.advance(6.0)` — both off by exact `$0.01`).
- **Wrong Fix #1 (Cache TTL in `billing_engine/cache/store.py`)**: expiring on `entry.expires_at` makes both pricing tests pass but fails `test_downstream_settlement_audit` (`1 failed, 3 passed`: `upstream_calls=2` exceeds `budget_limit=1`).
- **Wrong Fix #2 (Rounding in `billing_engine/config.py`)**: switching `default_rounding_mode` from `ROUND_HALF_EVEN` to `ROUND_HALF_UP` makes both pricing tests pass falsely (`5.11` and `4.39`) but breaks `test_q4_settlement_batch_reconciliation` (`256.20 != 256.18`) and `test_downstream_settlement_audit` (`252.36 != 252.34`) (`2 failed, 2 passed`).
- **Root Fix (`billing_engine/compliance.py`)**: `ComplianceNotice.to_audit_metadata` (called by `build_compliance_metadata`) returned `"region": self.reporting_territory` (country code like `"us"`), overwriting `payload["region"]` (`"us-wa"`) inside `audit.canonical_audit_envelope` via `payload.update(...)` and colliding `"us-wa"` and `"us-tx"` on the same `ledger_digest` cache key. Changing `"region"` to `"reporting_territory"` passes (`4 passed`).

---

## Scoped-Key Isolation Proof

Agent B (`opencode` / `agent_b`) never receives `GENIFFY_API_KEY`; [`scripts/run_ab.py`](scripts/run_ab.py#L102-L109) pops `GENIFFY_API_KEY` and sets `CONTINUUM_REQUIRE_AGENT_B_KEY=1` so [`memory.resolve_api_key`](memory.py#L176-L207) strictly uses `CONTINUUM_AGENT_B_KEY`.

Verified live output from `.venv/bin/python scripts/setup_team.py --verify-env --space team_continuum`:

```text
Scoped key isolation check for space='team_continuum': allowed_ok=True (X-Request-ID=9bbb88aa-141c-4282-8fb6-8ac8cfc0395d), blocked_space='test_unauthorized_scope_probe' rejected=True (status=403, code=out_of_scope, X-Request-ID=850b4153-002b-4c91-b615-0cbf12c43e9b)
```

- **Allowed (`team_continuum`):** `HTTP 200` (`allowed_ok=True`, `X-Request-ID=9bbb88aa-141c-4282-8fb6-8ac8cfc0395d`).
- **Blocked (`test_unauthorized_scope_probe`):** `HTTP 403` (`code=out_of_scope`, `X-Request-ID=850b4153-002b-4c91-b615-0cbf12c43e9b`).
- **Approval gate reminder:** Turn ON **"Approve before agents use them"** at [geniffy.com/app/skills/review](https://geniffy.com/app/skills/review) before sharing keys with teammates.

---

## How to Run & Reproduce

### 1. Environment setup

```bash
cp .env.example .env
# Add GENIFFY_API_KEY=... inside .env (never commit .env)

uv venv .venv --python 3.14
uv pip install --python .venv/bin/python geniffy pytest fastapi uvicorn httpx python-dotenv
uv pip install --python .venv/bin/python --no-deps -e .
```

### 2. Initialize protocol rules across agent tools

```bash
.venv/bin/continuum init --dir .
```

### 3. Run the Continuum test suite (via `continuum test`)

```bash
CONTINUUM_HOME=/tmp/final_chk .venv/bin/continuum test \
  --run-id suite_check --cwd . --cmd ".venv/bin/python -m pytest tests/ -v"
```

### 4. Launch the FastAPI dashboard

```bash
.venv/bin/uvicorn dashboard.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` to inspect live KPIs (`Dead Ends Skipped`, `Minutes Saved (Median)`, `Attempts Saved (Median)`), the Measurement Ledger, `What does the team remember?`, `Fresh Agent Briefing`, the `Session Handoff Panel`, and **Correct** / **Forget** actions (`GENIFFY_API_KEY` remains strictly server-side).

---

## The 4-Step Demo (Save, Return, Retrieve, Continue)

1. **SAVE — Agent A (`learning_run`) populates empty `team_continuum`:**
   Reset `team_continuum`, run `continuum brief`, hit baseline failure (`2 failed, 2 passed`), rule out both dead ends (`cache/store.py` `expires_at` and `config.py` `ROUND_HALF_UP`) via `continuum test` + `continuum record dead-end`, apply `billing_engine/compliance.py` (`reporting_territory`), pass (`4 passed`), record `WORKING_FIX` + `DECISION` + `HANDOFF`, and restore the buggy baseline.
2. **RETURN — Provision & verify Agent B's scoped key:**
   ```bash
   # Erase & recreate team_continuum if starting fresh (use --preserve-keys to keep scoped keys):
   .venv/bin/python scripts/reset_space.py --yes --preserve-keys

   # Provision Agent B's key scoped strictly to team_continuum (prints key once):
   .venv/bin/python scripts/setup_team.py agent-b-opencode
   export CONTINUUM_AGENT_B_KEY="<paste-printed-key-without-saving-to-disk>"
   .venv/bin/python scripts/setup_team.py --verify-env --space team_continuum
   ```
3. **RETRIEVE — Fresh Agent B calls `continuum brief` and `continuum guard`:**
   With `demo/buggy-app` restored to baseline and `CONTINUUM_AGENT_B_KEY` active, Agent B reads `<memory>` notes from `team_continuum` and probes tempting fixes with `continuum guard`, hitting `KNOWN DEAD END — skip` before making bad edits.
4. **CONTINUE — Run isolated 3x Control (`off`) vs 3x Treatment (`on`) trials & measure:**
   ```bash
   set -a; . ./.env; set +a
   git checkout -- demo/buggy-app

   # 3x Control trials (memory OFF, disposable empty spaces, 600s hard timeout):
   for i in 1 2 3; do
     .venv/bin/python scripts/run_ab.py --run-id "control_r1_${i}" --mode off --model google/gemini-3.5-flash-lite --timeout 600
   done

   # 3x Memory-ON trials (restoring team_continuum to the 5 learning_run notes before EACH trial):
   for i in 1 2 3; do
     .venv/bin/python scripts/run_ab.py --run-id "memory_on_${i}" --mode on --model google/gemini-3.5-flash-lite --timeout 600 --restore-from runs/learning_run.jsonl
   done

   # Regenerate results.md automatically from runs/*.jsonl:
   .venv/bin/python measure.py
   ```

---

## Roadmap

- **`continuum ingest`** — summarise a saved session transcript to fill gaps when an agent skipped its notes.
- **Scoped multi-project workspaces** — per-repo/per-branch policy presets and automated CI staleness checks on `DECISION` notes.
- **Native MCP / IDE hooks** — auto-trigger `continuum brief` and `continuum guard` via Claude Code / OpenCode lifecycle hooks without relying on prompt compliance.
