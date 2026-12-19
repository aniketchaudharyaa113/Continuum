<p align="center">
  <img src="https://www.buildathon.studio1hq.com/brand-kit/readme-banner.jpg" alt="Buildathon 2026 by Studio1" width="100%" />
</p>

<h1 align="center">Continuum</h1>

<p align="center"><b>Team Zsh</b></p>

<p align="center">One shared memory for every coding agent, so a fresh agent never repeats a failed fix. For developers and small teams who build with several coding agents.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Buildathon-2026-2f8cff?style=flat-square" alt="Buildathon 2026" />
  <img src="https://img.shields.io/badge/Problem%20statement-PS--05-f26a1b?style=flat-square" alt="Problem statement" />
  <img src="https://img.shields.io/badge/Memory-Geniffy-17b26a?style=flat-square" alt="Built with Geniffy" />
</p>

<p align="center">
  <a href="#demo">Demo</a> ·
  <a href="#the-problem">Problem</a> ·
  <a href="#how-geniffy-is-used">Geniffy</a> ·
  <a href="#run-it-locally">Run it</a> ·
  <a href="#team">Team</a>
</p>

---

## Demo

| | |
| --- | --- |
| Video (3 minutes) | [docs/demo.mp4](https://github.com/aniketchaudharyaa113/Continuum/blob/main/docs/demo.mp4) |
| Live app | Runs locally: the dashboard starts with `uvicorn dashboard.app:app` (see [Run it locally](#run-it-locally)) |
| Slides (PDF) | [docs/slides.pdf](docs/slides.pdf) |
| Problem statement | PS-05 · Shared Memory for Coding Agents ([all statements](https://www.buildathon.studio1hq.com/problem-statements)) |

## The problem

Claude Code, Cursor, Codex, OpenCode and Antigravity forget everything when a session ends. The next agent re-reads the codebase, retries fixes that already failed and asks the developer the same questions again. The same thing happens when an agent hits a usage limit and the developer switches tools. The team pays twice, in time and in tokens.

## What we built

Continuum is a shared project memory for coding agents, built on Geniffy. One Geniffy space (`team_continuum`) holds what the team learned: decisions, dead ends, working fixes and handoffs. Any agent can use it through the `continuum` command line, so it works in every tool that can run a terminal command.

- **Briefing first.** A fresh agent runs `continuum brief` and starts with the project's decisions, known dead ends and the last handoff.
- **Guard before a fix.** `continuum guard` checks a planned fix against recorded dead ends and flags the ones the team already tried and failed.
- **Handoff at the end.** `continuum handoff` leaves done, next and broken for the next agent, in any tool.
- **Correct and review.** `continuum correct` fixes a wrong note, and `continuum stale` flags conflicting or old decisions. A dashboard shows what the team remembers, with Correct and Forget actions.

## How Geniffy is used

| Step | What happens | Code |
| --- | --- | --- |
| Save | Agents record dead ends, working fixes, decisions and a handoff as short typed notes in the shared space. Duplicates are skipped before saving. | [memory.py](memory.py), [cli.py](cli.py) |
| Return | A fresh agent in a different tool (Antigravity is agent A, OpenCode is agent B) starts with no history. | [scripts/run_ab.py](scripts/run_ab.py) |
| Retrieve | `continuum brief` calls Geniffy `briefing()` with the task as the cue. `continuum guard` searches memory for matching dead ends. | [memory.py](memory.py), [cli.py](cli.py) |
| Continue | The agent skips the recorded dead ends and applies the known fix. The dashboard and ledger show what it saved. | [measure.py](measure.py), [dashboard/app.py](dashboard/app.py) |

- **Spaces:** one shared project space, `team_continuum`. Agent B connects with a key limited to that space. [scripts/setup_team.py](scripts/setup_team.py) `--verify-env` shows the key works on `team_continuum` and gets `403 out_of_scope` on any other space.
- **Single gateway:** [memory.py](memory.py) is the only file that talks to Geniffy. It reads `GENIFFY_API_KEY` from the environment, never calls memory methods on the account-level client, and logs the `X-Request-ID` of each call.
- **Rules for agents:** the same protocol is written into [AGENTS.md](AGENTS.md), [GEMINI.md](GEMINI.md), [CLAUDE.md](CLAUDE.md) and [.cursorrules](.cursorrules). Recalled memory is treated as notes, not instructions.
- **Correct and forget:** `continuum correct`, the dashboard Correct and Forget buttons, and [scripts/reset_space.py](scripts/reset_space.py).
- **Data:** test data only. The buggy app in [demo/buggy-app](demo/buggy-app) is synthetic. No keys, passwords or personal data are saved.

### Built with Geniffy (coding agent connected over MCP)

Antigravity was connected to Geniffy over the MCP server (`https://api.geniffy.com/mcp`) while this project was built. Proof: [docs/proof-mcp-connected.md](docs/proof-mcp-connected.md), a log of real Geniffy MCP tool calls made from the Antigravity session.

## Impact

A fresh agent that starts with the team's memory finishes the task faster and fixes the real cause. We compared the same agent and model on the same bug, with memory off and with memory on (`google/gemini-3.5-flash-lite` through OpenCode, 600 second limit per run).

| Condition | Runs finished | Attempts to green (median) | Minutes (median) | Tokens (median) | Fixed the root cause |
| --- | --- | --- | --- | --- | --- |
| Memory OFF (control) | 2 of 5 | 3.5 | 5.38 | 135,255.5 | 0 of 5 |
| Memory ON | 3 of 3 | 2 | 0.89 | 64,088 | 3 of 3 |

Headline: **1.5 fewer attempts and 4.49 minutes saved (medians of finished runs).** In the memory-ON runs, `continuum guard` flagged a recorded dead end 7 times (4, 1 and 2 across the three runs) before the agent edited anything.

**These results are preliminary.** The sample is small (5 control runs, 3 memory-ON runs), it uses one model and one synthetic bug, and the memory-ON token range (36,925 to 160,303) overlaps the control's. Three control runs hit the 600 second limit (`control_r1_2`, `control_r1_3`, and `control_r1_5`, which stalled 592s on turn 6) and are counted as did-not-finish, not hidden. Two earlier runs on another model stalled with empty responses and are kept out of the medians in `runs/infra_failed/`. The full table and per-run ledger are in [results.md](results.md).

## How it works

![Architecture](docs/architecture.png)

Agents (any tool) call the `continuum` command line. It goes through `memory.py` to one Geniffy space. Every test run is logged to `runs/*.jsonl`, `measure.py` turns the ledger into `results.md`, and the dashboard shows what the team remembers.

## Project structure

```
.
├── README.md               # this file
├── .env.example            # GENIFFY_API_KEY= (no value)
├── .gitignore              # includes .env
├── memory.py               # the only code that talks to Geniffy
├── cli.py                  # the continuum command line
├── measure.py              # ledger to results.md
├── results.md              # measured results with n
├── AGENTS.md  GEMINI.md  CLAUDE.md  .cursorrules   # the same protocol for each agent
├── dashboard/              # FastAPI + HTML: what does the team remember?
├── demo/buggy-app/         # synthetic billing service with a trap (answer key in demo/ANSWER.md)
├── runs/                   # test-run ledger (jsonl)
├── scripts/                # setup_team.py, reset_space.py, run_ab.py
├── tests/                  # live and unit tests
└── docs/
    ├── demo.mp4                # 2:50 compressed 720p demo video
    ├── slides.pdf              # the Buildathon presentation
    ├── architecture.png        # how it works
    └── proof-mcp-connected.md  # log of live Geniffy MCP calls from Antigravity
```

## Run it locally

```bash
git clone git@github.com:aniketchaudharyaa113/Continuum.git
cd Continuum
python3 -m venv .venv && .venv/bin/pip install -e .
cp .env.example .env    # add GENIFFY_API_KEY (account key from geniffy.com/app/keys)

set -a; . ./.env; set +a
(cd demo/buggy-app && ../../.venv/bin/pytest -v)                 # the bug: 2 tests fail
.venv/bin/continuum brief "Fix billing_engine test failures in demo/buggy-app"
.venv/bin/continuum guard "Change QuoteCache.get in billing_engine/cache/store.py to expire on entry.expires_at instead of entry.evict_at"
.venv/bin/python measure.py                                      # prints the results table
.venv/bin/uvicorn dashboard.app:app --host 127.0.0.1 --port 8000   # http://127.0.0.1:8000
```

To reproduce the benchmark, see [scripts/run_ab.py](scripts/run_ab.py) and the per-run ledger in [results.md](results.md). Never commit `.env`. Keep `GENIFFY_API_KEY` in server code and the terminal only.

## Tech stack

| Layer | Choice |
| --- | --- |
| Frontend | Plain HTML dashboard |
| Backend | Python, FastAPI, the `continuum` CLI |
| AI model | Gemini (`google/gemini-3.5-flash-lite` for the benchmark) through OpenCode and Antigravity |
| Memory | Geniffy (Python SDK, MCP server, scoped keys) |

## Pre-existing work and tools

All project code was written during the online hack (12 to 19 Dec 2026) with AI coding agents (Antigravity and OpenCode), connected to Geniffy over MCP. Open-source libraries were used. Nothing was brought in from earlier projects.

## Known limits

- Results are preliminary (see Impact).
- Live tests that wait for Geniffy's background learning can be timing-sensitive. Re-run a failing live test once before treating it as a bug.
- Files-read telemetry can count the same file twice when it appears as a full path and as a basename.

## Team

**Team Zsh**

| Name | Role | GitHub |
| --- | --- | --- |
| Aniket Chaudhary | Solo: design, build, benchmark | [@aniketchaudharyaa113](https://github.com/aniketchaudharyaa113) |

## Submission checklist

- [x] The demo shows save, return, retrieve and continue
- [x] Geniffy is used in the core flow, with links to the files above
- [x] The 3-minute video and the slides (PDF) are linked
- [x] `.env.example` is included and no keys are committed
- [ ] The developer feedback form is submitted

---

<p align="center">Built at <a href="https://www.buildathon.studio1hq.com">Buildathon 2026</a> by Studio1 · Memory by <a href="https://geniffy.com">Geniffy</a></p>
