"""Tests for measure.py ledger parsing and OFF vs ON comparison."""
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
