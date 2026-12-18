"""Tests for continuum stale (conflicting DECISION detection)."""
from __future__ import annotations

import uuid

import pytest

import cli
import memory


def test_cli_stale_formats_conflicting_decisions(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        memory,
        "find_stale_decisions",
        lambda **kwargs: [
            {
                "old_id": 11,
                "old_text": "Store currency codes in lowercase in cache keys.",
                "newer_id": 22,
                "newer_text": "Store currency codes in uppercase ISO-4217 in cache keys.",
                "reason": "Newer decision supersedes lowercase convention.",
            }
        ],
    )
    rc = cli.main(["stale"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "STALE DECISIONS (1)" in out
    assert "[old id=11]" in out
    assert "[new id=22]" in out
    assert "continuum correct 11 --text" in out


def test_live_stale_detects_conflicting_decisions_and_erases_space() -> None:
    test_space = f"test_stale_{uuid.uuid4().hex[:8]}"
    try:
        memory.remember(
            "DECISION",
            "All quote cache keys must use region country prefix only (for example 'us' instead of 'us-ca').",
            wait=True,
            space=test_space,
        )
        memory.remember(
            "DECISION",
            "All quote cache keys must preserve full sub-region codes like 'us-ca' and 'us-tx', never country-only prefixes.",
            wait=True,
            space=test_space,
        )
        findings = memory.find_stale_decisions(space=test_space)
        assert len(findings) >= 1, f"Expected conflicting DECISION finding, got {findings}"
    finally:
        memory.forget(space_name=test_space)
