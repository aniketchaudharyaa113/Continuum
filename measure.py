"""Objective measurement ledger reader for Continuum (reads runs/*.jsonl)."""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

APP_ROOT = Path(__file__).resolve().parent


@dataclass
class RunSummary:
    run_id: str
    agent: str
    mode: str  # "on" or "off"
    space: str
    project: Optional[str]
    started_epoch: float
    ended_epoch: float
    wall_minutes: float
    total_test_runs: int
    attempts_to_green: Optional[int]
    passed: bool
    dead_ends_skipped: int
    tokens: Optional[int]
    ledger_path: str

    @property
    def tokens_display(self) -> str:
        return str(self.tokens) if self.tokens is not None else "not measured"

    @property
    def attempts_display(self) -> str:
        if self.attempts_to_green is not None:
            return str(self.attempts_to_green)
        if self.total_test_runs == 0:
            return "no tests run"
        return f"did not pass ({self.total_test_runs})"


@dataclass
class AgentComparison:
    agent: str
    off_run: RunSummary
    on_run: RunSummary
    fewer_attempts: Optional[int]
    minutes_saved: float
    dead_ends_skipped_on: int

    @property
    def headline(self) -> str:
        attempts_str = (
            f"{self.fewer_attempts} fewer attempts"
            if self.fewer_attempts is not None
            else "N/A fewer attempts"
        )
        return f"{attempts_str}, {self.minutes_saved:.2f} minutes saved"


def _infer_mode(events: List[Dict[str, Any]], run_id: str) -> str:
    for ev in events:
        raw = str(ev.get("mode") or "").strip().lower()
        if raw in ("off", "memory_off", "control"):
            return "off"
        if raw in ("on", "memory_on"):
            return "on"
    for ev in events:
        space = str(ev.get("space") or "").lower()
        if "control" in space or "off" in space:
            return "off"
    if "off" in run_id.lower() or "control" in run_id.lower():
        return "off"
    return "on"


def _infer_field(events: List[Dict[str, Any]], key: str, default: str = "") -> str:
    for ev in events:
        val = ev.get(key)
        if val is not None and str(val).strip() and str(val).strip() != "unknown":
            return str(val).strip()
    for ev in events:
        val = ev.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return default


def summarize_run(path: Path) -> Optional[RunSummary]:
    """Parse a single ``runs/<run_id>.jsonl`` file into a RunSummary."""
    events: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue

    if not events:
        return None

    run_id = _infer_field(events, "run_id", path.stem)
    agent = _infer_field(events, "agent", "unknown")
    mode = _infer_mode(events, run_id)
    space = _infer_field(events, "space", "team_continuum")
    project_val = _infer_field(events, "project", "")
    project = project_val or None

    epochs = [float(ev["epoch_s"]) for ev in events if isinstance(ev.get("epoch_s"), (int, float))]
    started_epoch = min(epochs) if epochs else 0.0

    test_events = [ev for ev in events if ev.get("event") == "test"]
    attempts_to_green: Optional[int] = None
    green_epoch: Optional[float] = None
    for idx, tev in enumerate(test_events, start=1):
        if tev.get("passed") is True:
            attempts_to_green = idx
            if isinstance(tev.get("epoch_s"), (int, float)):
                green_epoch = float(tev["epoch_s"])
            break

    if green_epoch is not None:
        ended_epoch = green_epoch
    elif epochs:
        ended_epoch = max(epochs)
    else:
        ended_epoch = started_epoch

    if ended_epoch > started_epoch:
        wall_minutes = (ended_epoch - started_epoch) / 60.0
    elif len(test_events) == 1 and isinstance(test_events[0].get("duration_sec"), (int, float)):
        wall_minutes = float(test_events[0]["duration_sec"]) / 60.0
    else:
        wall_minutes = 0.0

    dead_ends_skipped = sum(
        1
        for ev in events
        if ev.get("event") == "dead_end_skip"
        or (ev.get("event") == "guard" and ev.get("skipped") is True)
    )

    token_values = [
        int(ev["tokens"])
        for ev in events
        if isinstance(ev.get("tokens"), int) and not isinstance(ev.get("tokens"), bool)
    ]
    tokens = sum(token_values) if token_values else None

    return RunSummary(
        run_id=run_id,
        agent=agent,
        mode=mode,
        space=space,
        project=project,
        started_epoch=started_epoch,
        ended_epoch=ended_epoch,
        wall_minutes=round(wall_minutes, 3),
        total_test_runs=len(test_events),
        attempts_to_green=attempts_to_green,
        passed=attempts_to_green is not None,
        dead_ends_skipped=dead_ends_skipped,
        tokens=tokens,
        ledger_path=str(path),
    )


def load_runs(runs_dir: Optional[Path] = None) -> List[RunSummary]:
    """Load and summarize all ``*.jsonl`` files in ``runs_dir``."""
    target = Path(runs_dir) if runs_dir else (APP_ROOT / "runs")
    if not target.exists():
        return []
    summaries: List[RunSummary] = []
    for path in sorted(target.glob("*.jsonl")):
        summary = summarize_run(path)
        if summary is not None:
            summaries.append(summary)
    summaries.sort(key=lambda r: r.started_epoch)
    return summaries


def compare_runs(runs: List[RunSummary]) -> List[AgentComparison]:
    """Pair memory OFF vs memory ON runs for the same agent (latest run per mode)."""
    by_agent: Dict[str, Dict[str, RunSummary]] = {}
    for r in runs:
        slot = by_agent.setdefault(r.agent, {})
        # Keep the latest run for each (agent, mode)
        prev = slot.get(r.mode)
        if prev is None or r.started_epoch >= prev.started_epoch:
            slot[r.mode] = r

    comparisons: List[AgentComparison] = []
    for agent, modes in sorted(by_agent.items()):
        if "off" in modes and "on" in modes:
            off_run = modes["off"]
            on_run = modes["on"]
            fewer: Optional[int] = None
            if off_run.attempts_to_green is not None and on_run.attempts_to_green is not None:
                fewer = off_run.attempts_to_green - on_run.attempts_to_green
            saved = round(off_run.wall_minutes - on_run.wall_minutes, 3)
            comparisons.append(
                AgentComparison(
                    agent=agent,
                    off_run=off_run,
                    on_run=on_run,
                    fewer_attempts=fewer,
                    minutes_saved=saved,
                    dead_ends_skipped_on=on_run.dead_ends_skipped,
                )
            )
    return comparisons


def _render_table(headers: List[str], rows: List[List[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = " | ".join(f"{{:<{w}}}" for w in widths)
    sep = "-+-".join("-" * w for w in widths)
    lines = [fmt.format(*headers), sep]
    for row in rows:
        lines.append(fmt.format(*row))
    return "\n".join(lines)


def format_report(runs: List[RunSummary]) -> str:
    """Format the full measurement report for CLI output."""
    if not runs:
        return "No runs recorded in runs/*.jsonl yet."

    sections: List[str] = []
    comparisons = compare_runs(runs)
    if comparisons:
        comp_rows: List[List[str]] = []
        for c in comparisons:
            comp_rows.append([
                c.agent,
                "OFF (control)",
                c.off_run.attempts_display,
                f"{c.off_run.wall_minutes:.2f}",
                str(c.off_run.dead_ends_skipped),
                c.off_run.tokens_display,
                c.off_run.run_id,
            ])
            comp_rows.append([
                c.agent,
                "ON (team)",
                c.on_run.attempts_display,
                f"{c.on_run.wall_minutes:.2f}",
                str(c.on_run.dead_ends_skipped),
                c.on_run.tokens_display,
                c.on_run.run_id,
            ])
        sections.append("=== Continuum Measurement: Same Agent, Memory OFF vs Memory ON ===")
        sections.append(
            _render_table(
                ["Agent", "Memory", "Test runs to green", "Wall-clock min", "Dead ends skipped", "Tokens", "Run ID"],
                comp_rows,
            )
        )
        for c in comparisons:
            sections.append(f"Headline ({c.agent}): {c.headline}")
    else:
        sections.append("No paired memory OFF vs memory ON runs for the same agent yet.")

    all_rows = [
        [
            r.run_id,
            r.agent,
            r.mode.upper(),
            r.space,
            r.attempts_display,
            f"{r.wall_minutes:.2f}",
            str(r.dead_ends_skipped),
            r.tokens_display,
        ]
        for r in runs
    ]
    sections.append("")
    sections.append("=== All Ledger Runs (runs/*.jsonl) ===")
    sections.append(
        _render_table(
            ["Run ID", "Agent", "Mode", "Space", "Test runs to green", "Wall-clock min", "Dead ends skipped", "Tokens"],
            all_rows,
        )
    )
    return "\n".join(sections)


def get_measurement_payload(runs_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Return structured measurement data for the dashboard API."""
    runs = load_runs(runs_dir)
    comparisons = compare_runs(runs)
    return {
        "runs": [
            {
                "run_id": r.run_id,
                "agent": r.agent,
                "mode": r.mode,
                "space": r.space,
                "project": r.project,
                "attempts_to_green": r.attempts_to_green,
                "attempts_display": r.attempts_display,
                "wall_minutes": r.wall_minutes,
                "dead_ends_skipped": r.dead_ends_skipped,
                "tokens": r.tokens,
                "tokens_display": r.tokens_display,
                "passed": r.passed,
            }
            for r in runs
        ],
        "comparisons": [
            {
                "agent": c.agent,
                "headline": c.headline,
                "fewer_attempts": c.fewer_attempts,
                "minutes_saved": c.minutes_saved,
                "off": {
                    "run_id": c.off_run.run_id,
                    "attempts_display": c.off_run.attempts_display,
                    "wall_minutes": c.off_run.wall_minutes,
                    "dead_ends_skipped": c.off_run.dead_ends_skipped,
                    "tokens_display": c.off_run.tokens_display,
                },
                "on": {
                    "run_id": c.on_run.run_id,
                    "attempts_display": c.on_run.attempts_display,
                    "wall_minutes": c.on_run.wall_minutes,
                    "dead_ends_skipped": c.on_run.dead_ends_skipped,
                    "tokens_display": c.on_run.tokens_display,
                },
            }
            for c in comparisons
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compare Continuum runs (memory OFF vs memory ON).")
    parser.add_argument("--runs-dir", default=None, help="Directory containing *.jsonl run logs (default: runs/)")
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    args = parser.parse_args(argv)
    runs_dir = Path(args.runs_dir) if args.runs_dir else None
    if args.json:
        print(json.dumps(get_measurement_payload(runs_dir), indent=2))
    else:
        print(format_report(load_runs(runs_dir)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
