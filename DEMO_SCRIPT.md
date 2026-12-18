# Continuum — 3-Minute Demo Video Script

Target runtime: **3:00** (180 seconds)
Tools on screen: Terminal + OpenCode + Continuum FastAPI Dashboard (`http://127.0.0.1:8000`)

---

## 0:00 – 0:25 | Hook & Problem (25s)
- **Visual:** Split screen showing `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.cursorrules`, and a failing `pytest` run in `demo/buggy-app/`.
- **Narration:**
  "Coding agents start every session with amnesia. If Antigravity rules out two wrong fixes on a multi-file bug and hands off to OpenCode or Cursor, the next agent starts cold and can burn attempts repeating the same mistakes. **Continuum** gives every coding agent one shared Geniffy memory space — `team_continuum` — behind a single CLI and objective test ledger."

## 0:25 – 1:05 | Step 1 — SAVE (Agent A leaves real history) (40s)
- **Visual:** Terminal inside `demo/buggy-app/`. Show Agent A (`antigravity_memory_on`) ledger & `continuum record dead-end` / `continuum handoff` commands.
- **Commands to show:**
  ```bash
  continuum init --dir .
  # Agent A tests cache TTL=0 (FAIL) and service.py tax recompute (FAIL), then records:
  continuum record dead-end --note "Disabling QuoteCache TTL=0 breaks cache-hit lookup test"
  continuum record dead-end --note "Recomputing tax on cached quote fails fractional 100.75 collision"
  # Root-cause fix in billing_engine/normalizer.py passes all 5 tests:
  continuum test
  continuum record fix --note "Keep full sub-region and Decimal precision in normalizer.py"
  continuum handoff --done "Fixed normalizer.py; 5/5 pass" --next "Verify OpenCode cold start" --broken "none"
  ```
- **Narration:**
  "Every call goes through `memory.py` into Geniffy space `team_continuum` — never owner personal memory — with `X-Request-ID` logged on every request. Notice every `continuum test` logs pass/fail and a SHA-256 git diff hash to `runs/<run_id>.jsonl`."

## 1:05 – 1:55 | Step 2 & 3 — RETURN & RETRIEVE (Cold-start OpenCode + Guard) (50s)
- **Visual:** Fresh terminal with `demo/buggy-app/` reset to buggy baseline. Run `continuum brief`, then `continuum guard` on a dead end, then run OpenCode cold-start with memory ON.
- **Commands to show:**
  ```bash
  continuum brief "Fix billing_engine test failures in demo/buggy-app"
  continuum guard "Disable QuoteCache TTL (ttl_seconds=0) in billing_engine/cache.py"
  # Output: KNOWN DEAD END — skip
  continuum guard "Keep full sub-region and Decimal precision in billing_engine/normalizer.py"
  # Output: OK — no matching dead end found
  ```
- **Narration:**
  "Now a brand-new cold-start agent — OpenCode — opens the repo. `AGENTS.md` tells it to run `continuum brief` first. Geniffy hands back the team's decisions, dead ends, and handoff inside `<memory>` notes. When OpenCode checks a tempting dead end with `continuum guard`, Continuum prints `KNOWN DEAD END — skip` and logs the skip event before a single line is edited."

## 1:55 – 2:35 | Step 4 — CONTINUE, MEASURE & DASHBOARD (40s)
- **Visual:** Run `.venv/bin/python measure.py`, then switch to browser at `http://127.0.0.1:8000` (`uvicorn dashboard.app:app`).
- **Narration:**
  "OpenCode fixes `normalizer.py`, passes `continuum test`, and `measure.py` reads `runs/*.jsonl` directly — zero fabricated numbers — comparing the same agent with memory OFF vs memory ON. In the local FastAPI dashboard (API key kept server-side), the team sees `context()` grouped by `DEAD_END`, `WORKING_FIX`, `DECISION`, and `HANDOFF`, the Handoff panel, and one-click **Correct** and **Forget** buttons on any memory item."

## 2:35 – 3:00 | Team Provisioning & Close (25s)
- **Visual:** Run `.venv/bin/python scripts/setup_team.py --dry-run alice bob` and highlight the `geniffy.com/app/skills/review` reminder + `continuum stale` check.
- **Narration:**
  "For teams, `scripts/setup_team.py` issues space-scoped teammate keys and reminds admins to turn on **Approve before agents use them** at `geniffy.com/app/skills/review`. And `continuum stale` flags older `DECISION` notes that conflict with newer ones. One shared memory across every agent — that's Continuum."
