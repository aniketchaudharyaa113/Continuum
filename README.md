# Continuum — Shared Memory for Coding Agents

> Studio1 Buildathon 2026 · PS-05: Shared Memory for Coding Agents (Path 2) · Powered by [Geniffy](https://docs.geniffy.com)

## The Problem

Coding agents wake up amnesiac on every session and across every tool.

When Agent A spends time ruling out tempting red herrings on a multi-file bug, switches sessions, or hands off work to a teammate using another tool (OpenCode, Claude Code, Cursor, or Antigravity):
- The next agent **re-attempts the same dead ends**, runs failing tests repeatedly, and burns wall-clock time and tokens.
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
4. **Objective measurement (`continuum test` + [`measure.py`](measure.py))** — logs every test execution (`timestamp`, `attempt`, `passed`, `returncode`, SHA-256 `diff_hash`, `changed_files`, optional `continuum telemetry` export tokens/files read) into `runs/<run_id>.jsonl`, and auto-generates [`results.md`](results.md) with zero fabricated numbers.
5. **Human visibility & hygiene ([`dashboard/`](dashboard/app.py) + `continuum correct` + `continuum stale`)** — displays live ledger counters, `Fresh Agent Briefing`, `What does the team remember?` grouped by type, the `Session Handoff Panel`, one-click `Correct`/`Forget`, and `continuum stale` to surface conflicting `DECISION` notes.

---

## Dashboard Preview

![Continuum Dashboard Overview](docs/dashboard-overview.png)

Full vertical capture: [docs/dashboard-full.png](docs/dashboard-full.png).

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
| FastAPI dashboard | Calls `memory.context`, `memory.list_memories`, `memory.recall`, `memory.correct_memory`, `memory.forget` | Server-side dashboard API backing [`dashboard/index.html`](dashboard/index.html) | [`dashboard/app.py`](dashboard/app.py#L84-L185) |
| Team setup & reset | Calls `memory.create_scoped_key`, `memory.verify_scoped_key_scope`, `memory.forget_space`, `memory.forget` | Provision `CONTINUUM_AGENT_B_KEY`, reset `team_continuum` cleanly (with `--preserve-keys` when keeping scoped keys) | [`scripts/setup_team.py`](scripts/setup_team.py#L68-L142) & [`scripts/reset_space.py`](scripts/reset_space.py#L30-L115) |
| Reproducible A/B harness | Calls `memory.forget`, `memory.remember`, `memory.handoff`, `memory.verify_scoped_key_scope`, `continuum` CLI | Run isolated OpenCode control (`off`) vs treatment (`on`) trials & replay `learning_run` baseline | [`scripts/run_ab.py`](scripts/run_ab.py#L1-L340) |

---

## The Bug Trap (`demo/buggy-app/`)

[`demo/buggy-app/`](demo/buggy-app) is a 23-file multi-module Python billing/pricing service designed so naive inspection immediately gravitates toward two tempting wrong fixes (the answer key stays in [`demo/ANSWER.md`](demo/ANSWER.md) and evaluation agents are instructed never to read it):

- **Baseline** (`pytest -q` inside `demo/buggy-app/`): `2 failed, 2 passed` (`test_post_window_seat_renewal_quote` gets `18.57` instead of `18.62` after `clock.advance(20.0)`; `test_growth_tier_overage_quote` gets `4.38` instead of `4.39` after `clock.advance(6.0)`).
- **Wrong Fix #1 (Cache TTL in `billing_engine/cache/store.py`)**: expiring on `entry.expires_at` (or sliding TTL refresh) verifiably fails (`1 failed, 3 passed` on `test_downstream_settlement_audit`: `upstream_calls=2` exceeds `budget_limit=1`).
- **Wrong Fix #2 (Rounding in `billing_engine/config.py`)**: switching `default_rounding_mode` from `ROUND_HALF_EVEN` to `ROUND_HALF_UP` verifiably fails (`3 failed, 1 passed`: `test_post_window_seat_renewal_quote`, `test_q4_settlement_batch_reconciliation` `256.20 != 256.18`, `test_downstream_settlement_audit` `252.36 != 252.34`).
- **Root Fix (`billing_engine/compliance.py`)**: `build_compliance_metadata` returned `"region": territory` (country code like `"us"`), which overwrote `payload["region"]` (`"us-wa"`) inside `audit.canonical_audit_envelope` via `payload.update(...)`, colliding `"us-wa"` and `"us-tx"` on the same `ledger_digest` cache key. Changing `"region": territory` to `"reporting_territory": territory` passes (`4 passed`).

---

## Key Scoping & Space Hygiene

- **Scoped Agent B key (`CONTINUUM_AGENT_B_KEY`)**: Never commit `.env` or keys, and never print keys to logs. Export Agent B's scoped key via environment variable `CONTINUUM_AGENT_B_KEY`; [`memory.resolve_api_key`](memory.py#L176-L207) routes `opencode` / `agent_b` through `CONTINUUM_AGENT_B_KEY`. Running `setup_team.py --verify-env --space team_continuum` checks live `200` access to `team_continuum` and confirms another space fails with `HTTP 403` (`out_of_scope`).
- **Approval gate reminder**: Turn ON **"Approve before agents use them"** at [geniffy.com/app/skills/review](https://geniffy.com/app/skills/review) before sharing keys with teammates.
- **Disposable test spaces & deduplication**: Every live test uses a unique disposable `test_*` space erased in `finally`, enforced by [`tests/conftest.py`](tests/conftest.py) and [`tests/test_hygiene.py`](tests/test_hygiene.py). `memory.remember` deduplicates equivalent `DEAD_END`, `WORKING_FIX`, `DECISION`, and `HANDOFF` notes. Reset `team_continuum` cleanly with `.venv/bin/python scripts/reset_space.py --yes`.

---

## How to Run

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
CONTINUUM_HOME=/tmp/continuum_test_check .venv/bin/continuum test \
  --run-id suite_check --cwd . --cmd ".venv/bin/python -m pytest tests/ -v"
```

### 4. Launch the FastAPI dashboard

```bash
.venv/bin/uvicorn dashboard.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` to inspect live KPIs (`Dead Ends Skipped`, `Minutes Saved (Median)`, `Attempts Saved (Median)`), the Measurement Ledger, `What does the team remember?`, `Fresh Agent Briefing`, the `Session Handoff Panel`, and **Correct** / **Forget** actions (`GENIFFY_API_KEY` remains strictly server-side).

---

## Observed Results (from `results.md`)

All metrics in [`results.md`](results.md) are generated automatically by [`measure.py`](measure.py) directly from `runs/*.jsonl`:

| Run ID | Agent | Condition | Space | Test runs to green | Wall-clock min | Dead ends re-attempted | Dead ends skipped | Files read | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `learning_run` | `antigravity` | `learning run` | `team_continuum` | `4` | `0.68` | `0` | `0` | `not measured` | `not measured` |

**Status of paired Agent B (`opencode`) 3+3 trials:** Not completed in this session due to an external provider quota block (`429 FreeUsageLimitError` across hosted `opencode/*-free` models after `20.6m tokens` / `99 sessions` reported by `opencode stats --days 1`, while local `ollama/qwen2.5:latest` stops after 1 turn with empty `content: []` at its 4096 context limit and disk free space `1.5G` prevents pulling larger local models). No control or memory-ON metrics were estimated or fabricated.

---

## The 4-Step Demo (Save, Return, Retrieve, Continue) & Reproduction

1. **Reset space & run Agent A (`learning run` — SAVE)**:
   Start from an empty `team_continuum`, run `continuum brief`, hit baseline failure (`2 failed, 2 passed`), rule out both dead ends (`cache/store.py` `expires_at` and `config.py` `ROUND_HALF_UP`) with `continuum test` + `continuum record dead-end`, fix `billing_engine/compliance.py`, pass (`4 passed`), record `WORKING_FIX` + `DECISION` + `HANDOFF`, and restore the buggy baseline.
2. **Return (Provision scoped key for Agent B)**:
   ```bash
   # Erase & recreate team_continuum if starting fresh:
   .venv/bin/python scripts/reset_space.py --yes

   # Provision Agent B's key scoped strictly to team_continuum (prints key once):
   .venv/bin/python scripts/setup_team.py agent-b-opencode
   export CONTINUUM_AGENT_B_KEY="<paste-printed-key-without-saving-to-disk>"
   .venv/bin/python scripts/setup_team.py --verify-env --space team_continuum
   ```
   Remember to turn ON **"Approve before agents use them"** at [geniffy.com/app/skills/review](https://geniffy.com/app/skills/review).
3. **Retrieve & Continue (Reproducible 3x Control `memory OFF` vs 3x Treatment `memory ON` via [`scripts/run_ab.py`](scripts/run_ab.py))**:
   Use one pinned OpenCode model and the identical prompt inside [`scripts/run_ab.py`](scripts/run_ab.py) across 3 isolated trials of Control (`--mode off`, disposable empty space `continuum_control_<run_id>`, `CONTINUUM_AGENT_B_KEY` unset) and 3 isolated trials of Treatment (`--mode on`, `CONTINUUM_SPACE=team_continuum`, `CONTINUUM_AGENT_B_KEY` set + `CONTINUUM_REQUIRE_AGENT_B_KEY=1`). Pass `--restore-from runs/learning_run.jsonl` before each memory-ON trial so `team_continuum` is cleared with `--preserve-keys` (keeping `CONTINUUM_AGENT_B_KEY` intact) and restored to the exact 5 learned notes from `learning_run`:
   ```bash
   set -a; . ./.env; set +a
   git checkout -- demo/buggy-app

   # 3x Control trials (memory OFF, isolated disposable spaces):
   for i in 1 2 3; do
     .venv/bin/python scripts/run_ab.py --run-id "control_off_${i}" --mode off --model google/gemini-3.6-flash --timeout 900
   done

   # 3x Treatment trials (memory ON, restoring team_continuum to learning_run before EACH trial):
   for i in 1 2 3; do
     .venv/bin/python scripts/run_ab.py --run-id "memory_on_${i}" --mode on --model google/gemini-3.6-flash --timeout 900 --restore-from runs/learning_run.jsonl
   done

   # Regenerate results.md automatically from runs/*.jsonl:
   .venv/bin/python measure.py
   ```
