"""Objective measurement ledger reader & results.md generator for Continuum (reads runs/*.jsonl)."""
from __future__ import annotations

import argparse
import json
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

APP_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class RecordedDeadEnd:
    """Signature of a recorded DEAD_END extracted from learning-run ledgers."""

    note: str
    diff_hash: Optional[str] = None
    files: Tuple[str, ...] = ()
    keywords: Tuple[str, ...] = ()


@dataclass
class RunSummary:
    run_id: str
    agent: str
    mode: str  # "on" or "off"
    role: str  # "learning" | "control" | "memory_on"
    role_label: str  # "learning run" | "control, memory OFF" | "memory ON"
    model: Optional[str]
    space: str
    project: Optional[str]
    started_epoch: float
    ended_epoch: float
    wall_minutes: float
    total_test_runs: int
    attempts_to_green: Optional[int]
    passed: bool
    dead_ends_skipped: int
    known_dead_ends_reattempted: int
    files_read: Optional[int]
    tokens: Optional[int]
    ledger_path: str
    surfaced_dead_end_notes: List[str] = field(default_factory=list)
    outcome: str = "passed"  # "passed" | "dnf" | "failed"
    outcome_reason: Optional[str] = None

    @property
    def tokens_display(self) -> str:
        return str(self.tokens) if self.tokens is not None else "not measured"

    @property
    def files_read_display(self) -> str:
        return str(self.files_read) if self.files_read is not None else "not measured"

    @property
    def attempts_display(self) -> str:
        if self.attempts_to_green is not None:
            return str(self.attempts_to_green)
        if self.outcome == "dnf":
            return self.outcome_reason or "did not finish within 600s"
        if self.total_test_runs == 0:
            return "no tests run"
        return f"did not pass ({self.total_test_runs})"


@dataclass
class GroupStats:
    role_label: str
    trial_count: int
    finished_count: int
    attempts_median: Optional[float]
    attempts_min: Optional[int]
    attempts_max: Optional[int]
    wall_minutes_median: Optional[float]
    wall_minutes_min: Optional[float]
    wall_minutes_max: Optional[float]
    reattempted_median: Optional[float]
    reattempted_min: Optional[int]
    reattempted_max: Optional[int]
    skipped_median: Optional[float]
    skipped_min: Optional[int]
    skipped_max: Optional[int]
    files_read_median: Optional[float]
    files_read_min: Optional[int]
    files_read_max: Optional[int]
    tokens_median: Optional[float]
    tokens_min: Optional[int]
    tokens_max: Optional[int]

    @property
    def completion_display(self) -> str:
        return f"{self.finished_count}/{self.trial_count} finished"

    def format_metric(
        self,
        med: Optional[float],
        lo: Optional[float | int],
        hi: Optional[float | int],
        *,
        decimals: int = 0,
    ) -> str:
        if med is None or lo is None or hi is None:
            return "not measured"
        if decimals == 0:
            m_str = f"{int(round(med))}" if float(med).is_integer() else f"{med:.1f}"
            lo_str, hi_str = f"{int(lo)}", f"{int(hi)}"
        else:
            m_str = f"{med:.{decimals}f}"
            lo_str = f"{float(lo):.{decimals}f}"
            hi_str = f"{float(hi):.{decimals}f}"
        if self.finished_count <= 1 or lo_str == hi_str:
            return m_str
        return f"{m_str} (range {lo_str}-{hi_str})"


@dataclass
class AgentComparison:
    agent: str
    model: Optional[str]
    off_run: RunSummary
    on_run: RunSummary
    off_runs: List[RunSummary]
    on_runs: List[RunSummary]
    off_stats: GroupStats
    on_stats: GroupStats
    fewer_attempts: Optional[float]
    minutes_saved: float
    dead_ends_skipped_on: int

    @property
    def headline(self) -> str:
        if len(self.off_runs) <= 1 and len(self.on_runs) <= 1:
            if self.fewer_attempts is not None:
                att_int = int(round(self.fewer_attempts))
                if att_int <= 0 and self.minutes_saved <= 0:
                    return (
                        f"Memory did not improve efficiency "
                        f"({att_int} fewer attempts, {self.minutes_saved:.2f} minutes saved)"
                    )
                return f"{att_int} fewer attempts, {self.minutes_saved:.2f} minutes saved"
            return f"N/A fewer attempts, {self.minutes_saved:.2f} minutes saved"

        if self.fewer_attempts is not None:
            att_fmt = (
                f"{int(self.fewer_attempts)}"
                if float(self.fewer_attempts).is_integer()
                else f"{self.fewer_attempts:.1f}"
            )
            if self.fewer_attempts <= 0 and self.minutes_saved <= 0:
                return (
                    f"No benefit observed from memory: {att_fmt} fewer attempts, "
                    f"{self.minutes_saved:.2f} minutes saved"
                )
            return f"{att_fmt} fewer attempts (median), {self.minutes_saved:.2f} minutes saved (median)"
        return f"N/A fewer attempts, {self.minutes_saved:.2f} minutes saved (median)"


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


def _infer_role(events: List[Dict[str, Any]], run_id: str, agent: str, mode: str) -> Tuple[str, str]:
    for ev in events:
        raw = str(ev.get("role") or "").strip().lower()
        if raw in ("learning", "learning_run"):
            return "learning", "learning run"
        if raw in ("control", "off"):
            return "control", "control, memory OFF"
        if raw in ("memory_on", "treatment", "on"):
            return "memory_on", "memory ON"
    rid = run_id.lower()
    if "learning" in rid or agent.lower() == "antigravity":
        return "learning", "learning run"
    if mode == "off":
        return "control", "control, memory OFF"
    return "memory_on", "memory ON"


def _extract_keywords(text: str) -> Tuple[str, ...]:
    tokens = re.findall(r"[A-Za-z0-9_./-]{4,}", text.lower())
    interesting: List[str] = []
    for tok in tokens:
        if any(
            m in tok
            for m in (
                "store.py",
                "rounding.py",
                "config.py",
                "expires_at",
                "evict_at",
                "ttl",
                "round_half_up",
                "round_half_even",
                "grace",
                "stale",
            )
        ):
            interesting.append(tok)
    return tuple(sorted(set(interesting)))


def _load_events(path: Path) -> List[Dict[str, Any]]:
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
    return events


def collect_recorded_dead_ends(paths: Sequence[Path]) -> List[RecordedDeadEnd]:
    """Extract recorded DEAD_END signatures from learning-run ledgers (or all if none tagged)."""
    learning_paths: List[Path] = []
    for p in paths:
        evs = _load_events(p)
        if any(str(ev.get("role") or "").strip().lower() in ("learning", "learning_run") for ev in evs) or (
            "learning" in p.stem.lower()
        ):
            learning_paths.append(p)
    source_paths = learning_paths or list(paths)

    dead_ends: List[RecordedDeadEnd] = []
    seen_notes: set[str] = set()
    for p in source_paths:
        for ev in _load_events(p):
            if ev.get("event") == "record" and str(ev.get("note_type") or "").upper() == "DEAD_END":
                note = str(ev.get("note") or "").strip()
                norm_key = note.lower() or str(ev.get("dead_end_diff_hash") or "")
                if not norm_key or norm_key in seen_notes:
                    continue
                seen_notes.add(norm_key)
                files = tuple(
                    str(f) for f in (ev.get("dead_end_files") or []) if isinstance(f, str) and f.strip()
                )
                dead_ends.append(
                    RecordedDeadEnd(
                        note=note,
                        diff_hash=ev.get("dead_end_diff_hash"),
                        files=files,
                        keywords=_extract_keywords(note),
                    )
                )
    return dead_ends


def _attempt_matches_dead_end(test_ev: Dict[str, Any], dead_end: RecordedDeadEnd) -> bool:
    if test_ev.get("passed") is True:
        return False
    t_hash = str(test_ev.get("diff_hash") or "").strip()
    if dead_end.diff_hash and t_hash and t_hash == dead_end.diff_hash:
        return True

    t_files = [str(f) for f in (test_ev.get("changed_files") or []) if isinstance(f, str)]
    t_excerpt = str(test_ev.get("diff_excerpt") or "").lower()
    if dead_end.files and t_files:
        for df in dead_end.files:
            df_base = Path(df).name
            if any(Path(tf).name == df_base or tf.endswith(df) or df.endswith(tf) for tf in t_files):
                return True

    if dead_end.keywords and (t_excerpt or t_files):
        joined = (t_excerpt + " " + " ".join(t_files)).lower()
        hits = sum(1 for kw in dead_end.keywords if kw in joined)
        if hits >= 2 or (hits >= 1 and any(kw.endswith(".py") and kw in joined for kw in dead_end.keywords)):
            return True
    return False


def _note_matches_dead_end(text: str, dead_end: RecordedDeadEnd) -> bool:
    lower = text.lower()
    if dead_end.keywords and any(kw in lower for kw in dead_end.keywords):
        return True
    de_words = set(re.findall(r"[a-z0-9_]{4,}", dead_end.note.lower()))
    txt_words = set(re.findall(r"[a-z0-9_]{4,}", lower))
    return len(de_words & txt_words) >= 3


def summarize_run(
    path: Path,
    *,
    recorded_dead_ends: Optional[Sequence[RecordedDeadEnd]] = None,
) -> Optional[RunSummary]:
    """Parse a single ``runs/<run_id>.jsonl`` file into a RunSummary."""
    events = _load_events(path)
    if not events:
        return None

    run_id = _infer_field(events, "run_id", path.stem)
    agent = _infer_field(events, "agent", "unknown")
    mode = _infer_mode(events, run_id)
    role, role_label = _infer_role(events, run_id, agent, mode)
    model_val = _infer_field(events, "model", "")
    model = model_val or None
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

    dead_ends = list(recorded_dead_ends or [])
    reattempted_indices: set[int] = set()
    if role != "learning" and dead_ends:
        for idx, de in enumerate(dead_ends):
            if any(_attempt_matches_dead_end(tev, de) for tev in test_events):
                reattempted_indices.add(idx)

    surfaced_notes: List[str] = []
    for ev in events:
        if ev.get("event") == "brief":
            for s in ev.get("surfaced_dead_ends") or []:
                if isinstance(s, str) and s.strip():
                    surfaced_notes.append(s.strip())
        elif ev.get("event") == "dead_end_skip" or (
            ev.get("event") == "guard" and ev.get("skipped") is True
        ):
            for s in ev.get("matched_texts") or []:
                if isinstance(s, str) and s.strip():
                    surfaced_notes.append(s.strip())
            if not ev.get("matched_texts") and ev.get("proposal"):
                surfaced_notes.append(str(ev["proposal"]))

    skip_events = sum(
        1
        for ev in events
        if ev.get("event") == "dead_end_skip"
        or (ev.get("event") == "guard" and ev.get("skipped") is True)
    )
    # Count only explicit dead_end_skip events logged by `continuum guard` before an edit.
    dead_ends_skipped = skip_events

    outcome = "passed" if attempts_to_green is not None else "failed"
    outcome_reason: Optional[str] = None
    if attempts_to_green is None:
        for ev in events:
            if ev.get("event") == "outcome" and str(ev.get("status") or "").strip().lower() == "dnf":
                outcome = "dnf"
                outcome_reason = str(ev.get("reason") or "did not finish within 600s").strip()
                break

    token_values = [
        int(ev["tokens"])
        for ev in events
        if isinstance(ev.get("tokens"), int) and not isinstance(ev.get("tokens"), bool)
    ]
    tokens = sum(token_values) if token_values else None

    files_read_counts = [
        int(ev["files_read_count"])
        for ev in events
        if isinstance(ev.get("files_read_count"), int)
        and not isinstance(ev.get("files_read_count"), bool)
    ]
    if not files_read_counts:
        for ev in events:
            fr = ev.get("files_read")
            if isinstance(fr, list) and fr:
                files_read_counts.append(len(fr))
    files_read = max(files_read_counts) if files_read_counts else None

    return RunSummary(
        run_id=run_id,
        agent=agent,
        mode=mode,
        role=role,
        role_label=role_label,
        model=model,
        space=space,
        project=project,
        started_epoch=started_epoch,
        ended_epoch=ended_epoch,
        wall_minutes=round(wall_minutes, 3),
        total_test_runs=len(test_events),
        attempts_to_green=attempts_to_green,
        passed=attempts_to_green is not None,
        dead_ends_skipped=dead_ends_skipped,
        known_dead_ends_reattempted=len(reattempted_indices),
        files_read=files_read,
        tokens=tokens,
        ledger_path=str(path),
        surfaced_dead_end_notes=surfaced_notes,
        outcome=outcome,
        outcome_reason=outcome_reason,
    )


def load_runs(runs_dir: Optional[Path] = None) -> List[RunSummary]:
    """Load and summarize all ``*.jsonl`` files in ``runs_dir``."""
    target = Path(runs_dir) if runs_dir else (APP_ROOT / "runs")
    if not target.exists():
        return []
    paths = sorted(target.glob("*.jsonl"))
    recorded_dead_ends = collect_recorded_dead_ends(paths)
    summaries: List[RunSummary] = []
    for path in paths:
        summary = summarize_run(path, recorded_dead_ends=recorded_dead_ends)
        if summary is not None:
            summaries.append(summary)
    summaries.sort(key=lambda r: r.started_epoch)
    return summaries


def _compute_group_stats(role_label: str, group: List[RunSummary]) -> GroupStats:
    finished = [r for r in group if r.passed]
    attempts = [r.attempts_to_green for r in finished if r.attempts_to_green is not None]
    walls = [r.wall_minutes for r in finished]
    reatt = [r.known_dead_ends_reattempted for r in finished]
    skips = [r.dead_ends_skipped for r in finished]
    f_reads = [r.files_read for r in finished if r.files_read is not None]
    toks = [r.tokens for r in finished if r.tokens is not None]

    return GroupStats(
        role_label=role_label,
        trial_count=len(group),
        finished_count=len(finished),
        attempts_median=float(statistics.median(attempts)) if attempts else None,
        attempts_min=min(attempts) if attempts else None,
        attempts_max=max(attempts) if attempts else None,
        wall_minutes_median=round(float(statistics.median(walls)), 3) if walls else None,
        wall_minutes_min=round(min(walls), 3) if walls else None,
        wall_minutes_max=round(max(walls), 3) if walls else None,
        reattempted_median=float(statistics.median(reatt)) if reatt else None,
        reattempted_min=min(reatt) if reatt else None,
        reattempted_max=max(reatt) if reatt else None,
        skipped_median=float(statistics.median(skips)) if skips else None,
        skipped_min=min(skips) if skips else None,
        skipped_max=max(skips) if skips else None,
        files_read_median=float(statistics.median(f_reads)) if f_reads else None,
        files_read_min=min(f_reads) if f_reads else None,
        files_read_max=max(f_reads) if f_reads else None,
        tokens_median=float(statistics.median(toks)) if toks else None,
        tokens_min=min(toks) if toks else None,
        tokens_max=max(toks) if toks else None,
    )


def compare_runs(runs: List[RunSummary]) -> List[AgentComparison]:
    """Compare memory OFF (control) vs memory ON (treatment) runs for the same agent."""
    by_agent: Dict[str, Dict[str, List[RunSummary]]] = {}
    for r in runs:
        if r.role == "learning":
            continue
        slot = by_agent.setdefault(r.agent, {"off": [], "on": []})
        if r.mode == "off":
            slot["off"].append(r)
        else:
            slot["on"].append(r)

    comparisons: List[AgentComparison] = []
    for agent, modes in sorted(by_agent.items()):
        off_list = sorted(modes["off"], key=lambda x: x.started_epoch)
        on_list = sorted(modes["on"], key=lambda x: x.started_epoch)
        if not off_list or not on_list:
            continue

        off_stats = _compute_group_stats("control, memory OFF", off_list)
        on_stats = _compute_group_stats("memory ON", on_list)

        fewer: Optional[float] = None
        if off_stats.attempts_median is not None and on_stats.attempts_median is not None:
            fewer = round(off_stats.attempts_median - on_stats.attempts_median, 3)
        if off_stats.wall_minutes_median is not None and on_stats.wall_minutes_median is not None:
            saved = round(off_stats.wall_minutes_median - on_stats.wall_minutes_median, 3)
        else:
            saved = 0.0
        model = next((r.model for r in (*off_list, *on_list) if r.model), None)

        comparisons.append(
            AgentComparison(
                agent=agent,
                model=model,
                off_run=off_list[-1],
                on_run=on_list[-1],
                off_runs=off_list,
                on_runs=on_list,
                off_stats=off_stats,
                on_stats=on_stats,
                fewer_attempts=fewer,
                minutes_saved=saved,
                dead_ends_skipped_on=int(round(on_stats.skipped_median or 0.0)),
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


def _render_markdown_table(headers: List[str], rows: List[List[str]]) -> str:
    header_line = "| " + " | ".join(headers) + " |"
    sep_line = "| " + " | ".join("---" for _ in headers) + " |"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([header_line, sep_line, *body])


def format_results_markdown(runs: List[RunSummary]) -> str:
    """Render results.md content computed strictly from runs/*.jsonl."""
    lines: List[str] = [
        "# Continuum Benchmark Results",
        "",
        "All metrics below are computed automatically by [measure.py](file:///home/aniket/december/measure.py) from `runs/*.jsonl` (no fabricated or estimated metrics).",
        "",
    ]
    if not runs:
        lines.append("No runs recorded in `runs/*.jsonl` yet.")
        lines.append("")
        return "\n".join(lines)

    comparisons = compare_runs(runs)
    if comparisons:
        lines.append("## A/B Summary (Same Agent & Model, Median and Range)")
        lines.append("")
        comp_rows: List[List[str]] = []
        for c in comparisons:
            model_tag = c.model or "default"
            for label, st in (("control, memory OFF", c.off_stats), ("memory ON", c.on_stats)):
                comp_rows.append([
                    c.agent,
                    model_tag,
                    label,
                    str(st.trial_count),
                    st.completion_display,
                    st.format_metric(st.attempts_median, st.attempts_min, st.attempts_max, decimals=0),
                    st.format_metric(st.wall_minutes_median, st.wall_minutes_min, st.wall_minutes_max, decimals=2),
                    st.format_metric(st.reattempted_median, st.reattempted_min, st.reattempted_max, decimals=0),
                    st.format_metric(st.skipped_median, st.skipped_min, st.skipped_max, decimals=0),
                    st.format_metric(st.files_read_median, st.files_read_min, st.files_read_max, decimals=0),
                    st.format_metric(st.tokens_median, st.tokens_min, st.tokens_max, decimals=0),
                ])
        lines.append(
            _render_markdown_table(
                [
                    "Agent",
                    "Model",
                    "Condition",
                    "Trials",
                    "Completion",
                    "Test runs to green",
                    "Wall-clock min",
                    "Dead ends re-attempted",
                    "Dead ends skipped",
                    "Files read",
                    "Tokens",
                ],
                comp_rows,
            )
        )
        lines.append("")
        for c in comparisons:
            on_skips = [r.dead_ends_skipped for r in c.on_runs if r.passed]
            skip_sum = sum(on_skips)
            skip_expr = "+".join(str(x) for x in on_skips)
            lines.append(f"**Headline ({c.agent}):** {c.headline}")
            lines.append("")
            lines.append(
                f"_Medians and ranges are computed over finished runs only; runs that did not finish within 600s (DNF) are included in `Trials` and `Completion`. "
                f"`Dead ends skipped` counts explicit `dead_end_skip` events logged by `continuum guard` before an edit (memory ON total: {skip_sum} = {skip_expr})._"
            )
        lines.append("")

    learning_runs = [r for r in runs if r.role == "learning"]
    if learning_runs:
        lines.append("## Learning Run (Agent A, Empty Space -> Populates `team_continuum`)")
        lines.append("")
        l_rows = [
            [
                r.run_id,
                r.agent,
                r.role_label,
                r.space,
                r.attempts_display,
                f"{r.wall_minutes:.2f}",
                str(r.total_test_runs),
                r.files_read_display,
                r.tokens_display,
            ]
            for r in learning_runs
        ]
        lines.append(
            _render_markdown_table(
                [
                    "Run ID",
                    "Agent",
                    "Label",
                    "Space",
                    "Test runs to green",
                    "Wall-clock min",
                    "Total test runs",
                    "Files read",
                    "Tokens",
                ],
                l_rows,
            )
        )
        lines.append("")

    lines.append("## Per-Trial Ledger Breakdown")
    lines.append("")
    all_rows = [
        [
            r.run_id,
            r.agent,
            r.model or "-",
            r.role_label,
            r.space,
            r.attempts_display,
            f"{r.wall_minutes:.2f}",
            str(r.known_dead_ends_reattempted),
            str(r.dead_ends_skipped),
            r.files_read_display,
            r.tokens_display,
        ]
        for r in runs
    ]
    lines.append(
        _render_markdown_table(
            [
                "Run ID",
                "Agent",
                "Model",
                "Condition",
                "Space",
                "Test runs to green",
                "Wall-clock min",
                "Dead ends re-attempted",
                "Dead ends skipped",
                "Files read",
                "Tokens",
            ],
            all_rows,
        )
    )
    lines.append("")
    return "\n".join(lines)


def write_results_markdown(runs: List[RunSummary], out_path: Path) -> Path:
    out_path.write_text(format_results_markdown(runs), encoding="utf-8")
    return out_path


def format_report(runs: List[RunSummary]) -> str:
    """Format the full measurement report for CLI output."""
    if not runs:
        return "No runs recorded in runs/*.jsonl yet."

    sections: List[str] = []
    comparisons = compare_runs(runs)
    if comparisons:
        comp_rows: List[List[str]] = []
        for c in comparisons:
            for label, st in (("control, memory OFF", c.off_stats), ("memory ON", c.on_stats)):
                comp_rows.append([
                    c.agent,
                    c.model or "-",
                    label,
                    str(st.trial_count),
                    st.completion_display,
                    st.format_metric(st.attempts_median, st.attempts_min, st.attempts_max, decimals=0),
                    st.format_metric(st.wall_minutes_median, st.wall_minutes_min, st.wall_minutes_max, decimals=2),
                    st.format_metric(st.reattempted_median, st.reattempted_min, st.reattempted_max, decimals=0),
                    st.format_metric(st.skipped_median, st.skipped_min, st.skipped_max, decimals=0),
                    st.format_metric(st.files_read_median, st.files_read_min, st.files_read_max, decimals=0),
                    st.format_metric(st.tokens_median, st.tokens_min, st.tokens_max, decimals=0),
                ])
        sections.append("=== Continuum Measurement: Same Agent, Memory OFF vs Memory ON (Finished-Run Medians & Completion) ===")
        sections.append(
            _render_table(
                [
                    "Agent",
                    "Model",
                    "Condition",
                    "Trials",
                    "Completion",
                    "Test runs to green",
                    "Wall-clock min",
                    "Dead ends re-attempted",
                    "Dead ends skipped",
                    "Files read",
                    "Tokens",
                ],
                comp_rows,
            )
        )
        for c in comparisons:
            on_skips = [r.dead_ends_skipped for r in c.on_runs if r.passed]
            sections.append(f"Headline ({c.agent}): {c.headline}")
            sections.append(
                f"Note: Medians/ranges cover finished runs only; DNF runs included in Completion. "
                f"Dead ends skipped = explicit continuum guard dead_end_skip events (ON total: {sum(on_skips)} = {'+'.join(str(x) for x in on_skips)})."
            )
    else:
        sections.append("No paired memory OFF vs memory ON runs for the same agent yet.")

    all_rows = [
        [
            r.run_id,
            r.agent,
            r.role_label,
            r.space,
            r.attempts_display,
            f"{r.wall_minutes:.2f}",
            str(r.known_dead_ends_reattempted),
            str(r.dead_ends_skipped),
            r.files_read_display,
            r.tokens_display,
        ]
        for r in runs
    ]
    sections.append("")
    sections.append("=== All Ledger Runs (runs/*.jsonl) ===")
    sections.append(
        _render_table(
            [
                "Run ID",
                "Agent",
                "Condition",
                "Space",
                "Test runs to green",
                "Wall-clock min",
                "Dead ends re-attempted",
                "Dead ends skipped",
                "Files read",
                "Tokens",
            ],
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
                "role": r.role,
                "role_label": r.role_label,
                "model": r.model,
                "space": r.space,
                "project": r.project,
                "attempts_to_green": r.attempts_to_green,
                "attempts_display": r.attempts_display,
                "wall_minutes": r.wall_minutes,
                "known_dead_ends_reattempted": r.known_dead_ends_reattempted,
                "dead_ends_skipped": r.dead_ends_skipped,
                "files_read": r.files_read,
                "files_read_display": r.files_read_display,
                "tokens": r.tokens,
                "tokens_display": r.tokens_display,
                "passed": r.passed,
                "outcome": r.outcome,
                "outcome_reason": r.outcome_reason,
            }
            for r in runs
        ],
        "comparisons": [
            {
                "agent": c.agent,
                "model": c.model,
                "headline": c.headline,
                "fewer_attempts": (
                    int(round(c.fewer_attempts))
                    if c.fewer_attempts is not None and float(c.fewer_attempts).is_integer()
                    else c.fewer_attempts
                ),
                "minutes_saved": c.minutes_saved,
                "dead_ends_skipped_on": c.dead_ends_skipped_on,
                "off": {
                    "run_id": c.off_run.run_id,
                    "trials": c.off_stats.trial_count,
                    "finished": c.off_stats.finished_count,
                    "completion_display": c.off_stats.completion_display,
                    "attempts_display": c.off_stats.format_metric(
                        c.off_stats.attempts_median, c.off_stats.attempts_min, c.off_stats.attempts_max, decimals=0
                    ),
                    "wall_minutes": c.off_stats.wall_minutes_median,
                    "wall_minutes_display": c.off_stats.format_metric(
                        c.off_stats.wall_minutes_median,
                        c.off_stats.wall_minutes_min,
                        c.off_stats.wall_minutes_max,
                        decimals=2,
                    ),
                    "reattempted_display": c.off_stats.format_metric(
                        c.off_stats.reattempted_median,
                        c.off_stats.reattempted_min,
                        c.off_stats.reattempted_max,
                        decimals=0,
                    ),
                    "dead_ends_skipped": int(round(c.off_stats.skipped_median or 0.0)),
                    "dead_ends_skipped_display": c.off_stats.format_metric(
                        c.off_stats.skipped_median, c.off_stats.skipped_min, c.off_stats.skipped_max, decimals=0
                    ),
                    "files_read_display": c.off_stats.format_metric(
                        c.off_stats.files_read_median,
                        c.off_stats.files_read_min,
                        c.off_stats.files_read_max,
                        decimals=0,
                    ),
                    "tokens_display": c.off_stats.format_metric(
                        c.off_stats.tokens_median, c.off_stats.tokens_min, c.off_stats.tokens_max, decimals=0
                    ),
                },
                "on": {
                    "run_id": c.on_run.run_id,
                    "trials": c.on_stats.trial_count,
                    "finished": c.on_stats.finished_count,
                    "completion_display": c.on_stats.completion_display,
                    "attempts_display": c.on_stats.format_metric(
                        c.on_stats.attempts_median, c.on_stats.attempts_min, c.on_stats.attempts_max, decimals=0
                    ),
                    "wall_minutes": c.on_stats.wall_minutes_median,
                    "wall_minutes_display": c.on_stats.format_metric(
                        c.on_stats.wall_minutes_median,
                        c.on_stats.wall_minutes_min,
                        c.on_stats.wall_minutes_max,
                        decimals=2,
                    ),
                    "reattempted_display": c.on_stats.format_metric(
                        c.on_stats.reattempted_median,
                        c.on_stats.reattempted_min,
                        c.on_stats.reattempted_max,
                        decimals=0,
                    ),
                    "dead_ends_skipped": int(round(c.on_stats.skipped_median or 0.0)),
                    "dead_ends_skipped_display": c.on_stats.format_metric(
                        c.on_stats.skipped_median, c.on_stats.skipped_min, c.on_stats.skipped_max, decimals=0
                    ),
                    "files_read_display": c.on_stats.format_metric(
                        c.on_stats.files_read_median,
                        c.on_stats.files_read_min,
                        c.on_stats.files_read_max,
                        decimals=0,
                    ),
                    "tokens_display": c.on_stats.format_metric(
                        c.on_stats.tokens_median, c.on_stats.tokens_min, c.on_stats.tokens_max, decimals=0
                    ),
                },
            }
            for c in comparisons
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compare Continuum runs (memory OFF vs memory ON).")
    parser.add_argument("--runs-dir", default=None, help="Directory containing *.jsonl run logs (default: runs/)")
    parser.add_argument("--out", default=None, help="Path to write Markdown summary (default: results.md when using default runs/)")
    parser.add_argument("--no-write", action="store_true", help="Do not write results.md")
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    args = parser.parse_args(argv)
    runs_dir = Path(args.runs_dir) if args.runs_dir else None
    runs = load_runs(runs_dir)

    if not args.no_write:
        target_out = Path(args.out) if args.out else (APP_ROOT / "results.md" if runs_dir is None else None)
        if target_out is not None:
            write_results_markdown(runs, target_out)

    if args.json:
        print(json.dumps(get_measurement_payload(runs_dir), indent=2))
    else:
        print(format_report(runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
