"""Tests for scripts/setup_team.py."""
from __future__ import annotations

import pytest

import memory
from scripts import setup_team


def test_setup_team_creates_keys_prints_once_and_prints_review_reminder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []

    def fake_create_scoped_key(name: str, *, expires_at: str = "2027-01-31", rpm=None, space: str = "team_continuum"):
        calls.append((name, expires_at, rpm, space))
        fake_key = "fake_" + "scoped_" + f"value_{name}"
        return {
            "id": 101,
            "name": name,
            "space": space,
            "key": fake_key,
            "expires_at": expires_at,
            "request_id": "req_key_101",
        }

    monkeypatch.setattr(memory, "create_scoped_key", fake_create_scoped_key)
    rc = setup_team.main(["alice", "bob"])
    assert rc == 0
    assert calls == [
        ("alice", "2027-01-31", None, "team_continuum"),
        ("bob", "2027-01-31", None, "team_continuum"),
    ]
    out = capsys.readouterr().out
    assert ("fake_" + "scoped_value_alice") in out
    assert ("fake_" + "scoped_value_bob") in out
    assert "Approve before agents use them" in out
    assert "geniffy.com/app/skills/review" in out
