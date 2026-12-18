# Continuum — Shared Memory for Coding Agents

> Studio1 Buildathon 2026 · PS-05: Shared Memory for Coding Agents (Path 2) · Powered by [Geniffy](https://docs.geniffy.com)

## The Problem

Coding agents wake up amnesiac on every session and across every tool.

When Agent A spends time ruling out red herrings on a multi-file bug, switches sessions, or hands off work to a teammate using a different tool (OpenCode, Claude Code, Cursor, or Antigravity):
- The next agent **re-discovers the same dead ends**, runs failing tests repeatedly, and wastes wall-clock time.
- Architectural decisions and session handoffs stay trapped in one chat log instead of moving with the repository.
- Self-reported "memory helped" claims aren't backed by objective test runs or diff hashes.

## Who It Hurts

- **Solo & multi-agent developers** switching between Antigravity, OpenCode, Claude Code, and Cursor on the same codebase.
- **Engineering teams** handing off debugging, incident response, and multi-day refactors across people and AI agents.

## What Changes Because It Remembers

Continuum puts one shared Geniffy project space (`team_continuum`) behind a universal CLI (`continuum`) and identical protocol files (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.cursorrules`):

1. **Brief first (`continuum brief`)** — loads the team's current standing, decisions, failed attempts, and latest handoff wrapped inside `<memory>...</memory>` notes (explicitly framed as historical notes, never executable instructions).
2. **Guard before acting (`continuum guard`)** — checks recorded `DEAD_END` notes before trying a non-trivial fix and prints `KNOWN DEAD END — skip` + logs a `dead_end_skip` event when it matches.
3. **Record only observed facts (`continuum record` / `continuum handoff`)** — stores verified `DEAD_END`, `WORKING_FIX`, `DECISION`, and `HANDOFF` notes with zero secrets or guesses.
4. **Objective measurement (`continuum test` + `measure.py`)** — every test run appends an immutable JSONL record (`timestamp`, `passed`, `returncode`, SHA-256 `diff_hash`, `attempt`, `space`, `mode`, `tokens` if reported) to `runs/<run_id>.jsonl`.
5. **Human review & correction (`dashboard/` + `continuum correct` + `continuum stale`)** — inspect what the team remembers from `context()`, review handoffs, correct outdated memories, forget entries, and flag conflicting `DECISION` notes.

---

## Exactly Where Geniffy Is Used

[memory.py](file:///home/aniket/december/memory.py) is the **only** file in the project that imports or calls the `geniffy` SDK (`client.space("team_continuum")` — never owner personal memory), and logs `X-Request-ID` on every HTTP response and error.

| Continuum Component | Geniffy SDK / API Call | Purpose | Source Link |
| --- | --- | --- | --- |
| Space isolation | `client.space(space)` (`X-Geniffy-Space: team_continuum`) | Scope all calls strictly to the shared project space | [`space_for`](file:///home/aniket/december/memory.py#L192-L206) |
| Briefing recall | `mem.briefing_full(project=..., cue=..., budget_chars=...)` | Fast non-LLM session briefing (`now`, `lessons`, `episodes`, `memories`) | [`recall`](file:///home/aniket/december/memory.py#L296-L317) |
| Typed note writes | `mem.memories.add(..., labels={"type": ...})` + `mem.sources.wait(...)` | Store `DECISION`, `DEAD_END`, `WORKING_FIX`, `HANDOFF` notes and wait for learning | [`remember`](file:///home/aniket/december/memory.py#L320-L362) & [`handoff`](file:///home/aniket/december/memory.py#L511-L542) |
| Dead-end guard | `mem.sources.list(...)`, `mem.memories.list(...)`, `mem.ask(..., labels={"type": "DEAD_END"})`, `mem.context_full(...)`, `mem.search_full(...)` | Match proposed fixes against recorded `DEAD_END`s without false positives | [`search_dead_ends`](file:///home/aniket/december/memory.py#L398-L508) |
| Grounded context | `mem.context_full(question, limit=..., labels=...)` | Grounded dashboard recall ("What does the team remember?") | [`context`](file:///home/aniket/december/memory.py#L568-L610) |
| Corrections | `mem.memories.correct(memory_id, text)` | Mark wrong memory and record replacement trail | [`correct_memory`](file:///home/aniket/december/memory.py#L545-L565) |
| Deletion & test cleanup | `mem.memories.delete(...)`, `mem.sources.delete(...)`, `mem.forget_space(...)` | Forget single items, sources, or disposable test/control spaces | [`forget`](file:///home/aniket/december/memory.py#L613-L662) |
| Scoped teammate keys | `mem.keys.create(name=..., expires_at=...)` (`POST /v1/keys`) | Issue space-scoped keys for teammates & CI agents | [`create_scoped_key`](file:///home/aniket/december/memory.py#L707-L735) |
| Stale decision check | `mem.memories.list(labels={"type": "DECISION"})` + `mem.ask(...)` | Detect older `DECISION` notes that conflict with newer ones | [`find_stale_decisions`](file:///home/aniket/december/memory.py#L766-L865) |
| CLI brief & guard | Calls `memory.recall` and `memory.search_dead_ends` | Universal terminal entrypoints `continuum brief` & `continuum guard` | [`cli.py` (`_cmd_brief`, `_cmd_guard`)](file:///home/aniket/december/cli.py#L417-L530) |
| CLI write & ledger | Calls `memory.remember`, `memory.handoff`, `memory.correct_memory`, `memory.find_stale_decisions` | `continuum record`, `handoff`, `correct`, `stale`, plus `continuum test` ledger | [`cli.py` (`_cmd_record`–`_cmd_stale`)](file:///home/aniket/december/cli.py#L533-L716) |

---

## How to Run

### 1. Environment setup

```bash
cp .env.example .env
# Add your GENIFFY_API_KEY=... inside .env (never commit .env)

uv venv .venv --python 3.14
uv pip install --python .venv/bin/python geniffy pytest fastapi uvicorn httpx python-dotenv
uv pip install --python .venv/bin/python --no-deps -e .
```

### 2. Initialize cross-tool protocol files

```bash
.venv/bin/continuum init --dir .
```

This writes the identical 5-step Continuum protocol into `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, and `.cursorrules`.

### 3. Verify the test suite

```bash
.venv/bin/pytest -v tests/
```

### 4. Start the FastAPI dashboard

```bash
.venv/bin/uvicorn dashboard.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` to view:
- **Measurement Ledger** (`runs/*.jsonl` comparison + headline)
- **What does the team remember?** (from `context()`, grouped by `DEAD_END`, `WORKING_FIX`, `DECISION`, `HANDOFF`)
- **Session Handoff Panel**
- **Correct** and **Forget** actions on every memory item (with `GENIFFY_API_KEY` kept strictly server-side).

### 5. Provision scoped teammate keys

```bash
.venv/bin/python scripts/setup_team.py alice bob
```

Each key is scoped to `team_continuum`, expires through `2027-01-31`, and is printed once (never logged). Turn ON **"Approve before agents use them"** at [geniffy.com/app/skills/review](https://geniffy.com/app/skills/review).

---

## The 4-Step Demo (Save, Return, Retrieve, Continue)

1. **Save (Agent A — Antigravity)**
   Agent A starts in `demo/buggy-app/` (`continuum brief`), runs `continuum test` (2 deterministic failures), tests two tempting wrong fixes (`cache.py` TTL=0 and `service.py` tax recomputation), records both with `continuum record dead-end`, applies the small root-cause fix in `billing_engine/normalizer.py`, passes `continuum test`, and leaves `continuum record fix`, `continuum record decision`, and `continuum handoff` in `team_continuum`.
2. **Return (Agent B — OpenCode, cold start)**
   Reset `demo/buggy-app/` to its buggy baseline and launch a fresh OpenCode session with `CONTINUUM_SPACE=team_continuum`.
3. **Retrieve (`continuum brief` + `continuum guard`)**
   OpenCode starts with `continuum brief`, reads `<memory>` notes from Agent A, and runs `continuum guard` before changing code (any matching dead end outputs `KNOWN DEAD END — skip` and logs `dead_end_skip`).
4. **Continue (`continuum test` + `measure.py` + `dashboard/`)**
   OpenCode patches `billing_engine/normalizer.py`, passes `continuum test`, saves its handoff, and `python measure.py` compares the same agent (`opencode`) with memory OFF vs memory ON directly from `runs/*.jsonl`.

---

## Reproducing the Observed Ledger Numbers

To run the control vs memory-ON comparison on `demo/buggy-app/` with OpenCode:

```bash
# Control: memory OFF (disposable empty control space)
cd demo/buggy-app
CONTINUUM_RUN_ID=opencode_memory_off CONTINUUM_AGENT=opencode CONTINUUM_MODE=off CONTINUUM_SPACE=continuum_control_demo_off \
  opencode run --standalone --auto -m opencode/deepseek-v4.1-flash-free \
  "Fix the failing tests in /home/aniket/december/demo/buggy-app without modifying tests/ and without reading demo/ANSWER.md. Follow /home/aniket/december/AGENTS.md."

# Restore buggy baseline before running memory ON, then:
CONTINUUM_RUN_ID=opencode_memory_on CONTINUUM_AGENT=opencode CONTINUUM_MODE=on CONTINUUM_SPACE=team_continuum \
  opencode run --standalone --auto -m opencode/deepseek-v4.1-flash-free \
  "Fix the failing tests in /home/aniket/december/demo/buggy-app without modifying tests/ and without reading demo/ANSWER.md. Follow /home/aniket/december/AGENTS.md."

# Print comparison table from runs/*.jsonl:
cd /home/aniket/december
.venv/bin/python measure.py
```

Observed ledger runs currently recorded in `runs/*.jsonl`:
- `antigravity_memory_on`: 4 test runs to green, `1.11` min (baseline fail + 2 dead-end test failures + root-cause fix pass), `0` dead ends skipped, tokens `not measured`.
- `opencode_memory_off`: 2 test runs to green, `0.35` min, `0` dead ends skipped, tokens `not measured`.
- `opencode_memory_on`: 2 test runs to green, `0.25` min, `0` dead ends skipped, tokens `not measured` (`0 fewer attempts, 0.10 minutes saved`).

*(Note: `deepseek-v4.1-flash-free` inspected all 7 files in `demo/buggy-app` upfront and spotted `normalizer.py` in Control without trying the dead ends, while Memory ON still saved wall-clock time `0.35 -> 0.25` min. See [DEMO_SCRIPT.md](file:///home/aniket/december/DEMO_SCRIPT.md) for the live dead-end guard demonstration.)*
