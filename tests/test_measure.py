"""Tests for measure.py ledger parsing, 3-trial median/range stats, dead-end matching, and results.md."""
from __future__ import annotations

import json
from pathlib import Path

import measure


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_measure_compares_same_agent_off_vs_on_and_reports_headline(tmp_path: Path) -> None:
    _write_jsonl(
        tmp_path / "opencode_off.jsonl",
        [
            {"event": "brief", "run_id": "opencode_off", "agent": "opencode", "mode": "off", "space": "continuum_control", "epoch_s": 1000.0},
            {"event": "test", "run_id": "opencode_off", "agent": "opencode", "mode": "off", "passed": False, "epoch_s": 1060.0},
            {"event": "test", "run_id": "opencode_off", "agent": "opencode", "mode": "off", "passed": False, "epoch_s": 1120.0},
            {"event": "test", "run_id": "opencode_off", "agent": "opencode", "mode": "off", "passed": True, "epoch_s": 1180.0},
        ],
    )
    _write_jsonl(
        tmp_path / "opencode_on.jsonl",
        [
            {"event": "brief", "run_id": "opencode_on", "agent": "opencode", "mode": "on", "space": "team_continuum", "epoch_s": 2000.0},
            {"event": "dead_end_skip", "run_id": "opencode_on", "agent": "opencode", "mode": "on", "skipped": True, "epoch_s": 2010.0},
            {"event": "dead_end_skip", "run_id": "opencode_on", "agent": "opencode", "mode": "on", "skipped": True, "epoch_s": 2020.0},
            {"event": "test", "run_id": "opencode_on", "agent": "opencode", "mode": "on", "passed": True, "epoch_s": 2045.0},
        ],
    )

    runs = measure.load_runs(tmp_path)
    comparisons = measure.compare_runs(runs)
    assert len(comparisons) == 1
    comp = comparisons[0]
    assert comp.agent == "opencode"
    assert comp.off_run.attempts_to_green == 3
    assert comp.on_run.attempts_to_green == 1
    assert comp.fewer_attempts == 2
    assert comp.off_run.wall_minutes == 3.0
    assert comp.on_run.wall_minutes == 0.75
    assert comp.minutes_saved == 2.25
    assert comp.dead_ends_skipped_on == 2
    assert comp.off_run.tokens_display == "not measured"
    assert comp.off_run.files_read_display == "not measured"
    assert comp.headline == "2 fewer attempts, 2.25 minutes saved"

    report = measure.format_report(runs)
    assert "not measured" in report
    assert "Headline (opencode): 2 fewer attempts, 2.25 minutes saved" in report


def test_measure_sums_tokens_only_when_reported(tmp_path: Path) -> None:
    _write_jsonl(
        tmp_path / "with_tokens.jsonl",
        [
            {"event": "brief", "run_id": "with_tokens", "agent": "claude", "mode": "on", "epoch_s": 10.0, "tokens": 1200},
            {"event": "test", "run_id": "with_tokens", "agent": "claude", "mode": "on", "passed": True, "epoch_s": 40.0, "tokens": 800},
        ],
    )
    runs = measure.load_runs(tmp_path)
    assert runs[0].tokens == 2000
    assert runs[0].tokens_display == "2000"


def test_measure_three_trials_median_range_dead_ends_and_results_md(tmp_path: Path) -> None:
    _write_jsonl(
        tmp_path / "00_learning.jsonl",
        [
            {"event": "run_start", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "space": "team_continuum", "epoch_s": 100.0},
            {"event": "test", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "attempt": 1, "passed": False, "diff_hash": "base", "changed_files": [], "epoch_s": 110.0},
            {"event": "test", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "attempt": 2, "passed": False, "diff_hash": "ttl_dead", "changed_files": ["billing_engine/cache/store.py"], "epoch_s": 130.0},
            {"event": "record", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "note_type": "DEAD_END", "note": "Expiring at expires_at in cache/store.py breaks SLA", "dead_end_diff_hash": "ttl_dead", "dead_end_files": ["billing_engine/cache/store.py"], "epoch_s": 140.0},
            {"event": "test", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "attempt": 3, "passed": True, "diff_hash": "good", "changed_files": ["billing_engine/compliance.py"], "epoch_s": 180.0},
        ],
    )

    for idx, (att, end_s, toks, fcount, reatt) in enumerate(
        [(3, 280.0, 22000, 14, True), (4, 340.0, 28000, 16, True), (2, 220.0, 18000, 11, False)],
        start=1,
    ):
        evs = [
            {"event": "brief", "run_id": f"control_off_{idx}", "role": "control", "agent": "opencode", "model": "opencode/iceman-free", "mode": "off", "epoch_s": 100.0},
        ]
        for step in range(1, att):
            evs.append({
                "event": "test",
                "run_id": f"control_off_{idx}",
                "agent": "opencode",
                "mode": "off",
                "attempt": step,
                "passed": False,
                "diff_hash": "ttl_dead" if (reatt and step == 2) else f"fail_{step}",
                "changed_files": ["billing_engine/cache/store.py"] if (reatt and step == 2) else [],
                "epoch_s": 100.0 + step * 40.0,
            })
        evs.append({"event": "test", "run_id": f"control_off_{idx}", "agent": "opencode", "mode": "off", "attempt": att, "passed": True, "diff_hash": "good", "changed_files": ["billing_engine/compliance.py"], "epoch_s": end_s})
        evs.append({"event": "telemetry", "run_id": f"control_off_{idx}", "agent": "opencode", "mode": "off", "tokens": toks, "files_read_count": fcount, "epoch_s": end_s})
        _write_jsonl(tmp_path / f"01_off_{idx}.jsonl", evs)

    for idx, (end_s, toks, fcount) in enumerate(
        [(130.0, 12000, 6), (145.0, 14000, 7), (136.0, 13000, 6)],
        start=1,
    ):
        _write_jsonl(
            tmp_path / f"02_on_{idx}.jsonl",
            [
                {"event": "brief", "run_id": f"memory_on_{idx}", "role": "memory_on", "agent": "opencode", "model": "opencode/iceman-free", "mode": "on", "surfaced_dead_ends": ["Expiring at expires_at in cache/store.py breaks SLA"], "epoch_s": 100.0},
                {"event": "dead_end_skip", "run_id": f"memory_on_{idx}", "agent": "opencode", "mode": "on", "skipped": True, "matched_texts": ["cache/store.py expires_at"], "epoch_s": 110.0},
                {"event": "test", "run_id": f"memory_on_{idx}", "agent": "opencode", "mode": "on", "attempt": 1, "passed": True, "diff_hash": "good", "changed_files": ["billing_engine/compliance.py"], "epoch_s": end_s},
                {"event": "telemetry", "run_id": f"memory_on_{idx}", "agent": "opencode", "mode": "on", "tokens": toks, "files_read_count": fcount, "epoch_s": end_s},
            ],
        )

    runs = measure.load_runs(tmp_path)
    comps = measure.compare_runs(runs)
    assert len(comps) == 1
    c = comps[0]
    assert c.off_stats.trial_count == 3
    assert c.on_stats.trial_count == 3
    assert c.off_stats.attempts_median == 3.0
    assert (c.off_stats.attempts_min, c.off_stats.attempts_max) == (2, 4)
    assert c.on_stats.attempts_median == 1.0
    assert c.fewer_attempts == 2.0
    assert c.off_stats.reattempted_median == 1.0
    assert c.on_stats.reattempted_median == 0.0
    assert c.on_stats.skipped_median == 1.0

    md_path = tmp_path / "results.md"
    measure.write_results_markdown(runs, md_path)
    md = md_path.read_text(encoding="utf-8")
    assert "control, memory OFF" in md
    assert "memory ON" in md
    assert "learning run" in md
    assert "3 (range 2-4)" in md
    assert "2 fewer attempts (median)" in md


def test_measure_dnf_completion_and_explicit_guard_skips_only(tmp_path: Path) -> None:
    _write_jsonl(
        tmp_path / "00_learning.jsonl",
        [
            {"event": "run_start", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "epoch_s": 100.0},
            {"event": "record", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "note_type": "DEAD_END", "note": "cache/store.py expires_at fails SLA", "dead_end_files": ["cache/store.py"], "epoch_s": 120.0},
            {"event": "test", "run_id": "learning_run", "role": "learning", "agent": "antigravity", "mode": "on", "attempt": 1, "passed": True, "epoch_s": 150.0},
        ],
    )
    _write_jsonl(
        tmp_path / "control_ok.jsonl",
        [
            {"event": "run_start", "run_id": "control_ok", "role": "control", "agent": "opencode", "mode": "off", "epoch_s": 200.0},
            {"event": "test", "run_id": "control_ok", "agent": "opencode", "mode": "off", "attempt": 1, "passed": False, "epoch_s": 210.0},
            {"event": "test", "run_id": "control_ok", "agent": "opencode", "mode": "off", "attempt": 2, "passed": True, "epoch_s": 320.0},
            {"event": "telemetry", "run_id": "control_ok", "agent": "opencode", "mode": "off", "tokens": 1000, "files_read_count": 4, "epoch_s": 325.0},
        ],
    )
    _write_jsonl(
        tmp_path / "control_dnf.jsonl",
        [
            {"event": "run_start", "run_id": "control_dnf", "role": "control", "agent": "opencode", "mode": "off", "epoch_s": 400.0},
            {"event": "test", "run_id": "control_dnf", "agent": "opencode", "mode": "off", "attempt": 1, "passed": False, "changed_files": ["audit.py"], "epoch_s": 450.0},
            {"event": "record", "run_id": "control_dnf", "agent": "opencode", "mode": "off", "note_type": "DEAD_END", "note": "audit.py own attempt failed", "dead_end_files": ["audit.py"], "epoch_s": 460.0},
            {"event": "telemetry", "run_id": "control_dnf", "agent": "opencode", "mode": "off", "tokens": 9000, "files_read_count": 12, "epoch_s": 1000.0},
            {"event": "outcome", "run_id": "control_dnf", "agent": "opencode", "mode": "off", "status": "dnf", "reason": "did not finish within 600s", "epoch_s": 1000.1},
        ],
    )
    _write_jsonl(
        tmp_path / "memory_on.jsonl",
        [
            {"event": "run_start", "run_id": "memory_on", "role": "memory_on", "agent": "opencode", "mode": "on", "epoch_s": 1100.0},
            {"event": "brief", "run_id": "memory_on", "agent": "opencode", "mode": "on", "surfaced_dead_ends": ["cache/store.py expires_at fails SLA", "ROUND_HALF_UP fails reconciliation"], "epoch_s": 1102.0},
            {"event": "dead_end_skip", "run_id": "memory_on", "agent": "opencode", "mode": "on", "skipped": True, "epoch_s": 1105.0},
            {"event": "test", "run_id": "memory_on", "agent": "opencode", "mode": "on", "attempt": 1, "passed": True, "epoch_s": 1160.0},
        ],
    )

    runs = measure.load_runs(tmp_path)
    dnf = next(r for r in runs if r.run_id == "control_dnf")
    assert dnf.outcome == "dnf"
    assert dnf.attempts_display == "did not finish within 600s"
    assert dnf.known_dead_ends_reattempted == 0

    mem_on = next(r for r in runs if r.run_id == "memory_on")
    assert mem_on.dead_ends_skipped == 1

    comp = measure.compare_runs(runs)[0]
    assert comp.off_stats.trial_count == 2
    assert comp.off_stats.finished_count == 1
    assert comp.off_stats.completion_display == "1/2 finished"
    assert comp.off_stats.wall_minutes_median == 2.0
    assert comp.off_stats.tokens_median == 1000.0
