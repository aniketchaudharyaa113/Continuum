"""Tests for dashboard FastAPI routes, briefing panel, counters, Correct, and Forget actions."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dashboard.app import app
import memory


def test_dashboard_state_correct_and_forget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "run_off.jsonl").write_text(
        json.dumps({"event": "brief", "run_id": "run_off", "agent": "opencode", "mode": "off", "space": "continuum_control", "epoch_s": 100.0})
        + "\n"
        + json.dumps({"event": "test", "run_id": "run_off", "agent": "opencode", "mode": "off", "passed": False, "epoch_s": 160.0})
        + "\n"
        + json.dumps({"event": "test", "run_id": "run_off", "agent": "opencode", "mode": "off", "passed": True, "epoch_s": 220.0})
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "run_on.jsonl").write_text(
        json.dumps({"event": "brief", "run_id": "run_on", "agent": "opencode", "mode": "on", "epoch_s": 300.0})
        + "\n"
        + json.dumps({"event": "dead_end_skip", "run_id": "run_on", "agent": "opencode", "mode": "on", "skipped": True, "epoch_s": 310.0})
        + "\n"
        + json.dumps({"event": "test", "run_id": "run_on", "agent": "opencode", "mode": "on", "passed": True, "epoch_s": 330.0})
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CONTINUUM_RUNS_DIR", str(tmp_path))

    sample_memories = [
        {"id": 1, "text": "[DEAD_END] TTL=0 fails cache hit test", "type": "DEAD_END", "source": {"title": "DEAD_END", "labels": {"type": "DEAD_END"}}},
        {"id": 2, "text": "[WORKING_FIX] Keep full region in compliance", "type": "WORKING_FIX", "source": {"title": "WORKING_FIX", "labels": {"type": "WORKING_FIX"}}},
        {"id": 3, "text": "[HANDOFF] Done: fixed compliance | Next: run demo", "type": "HANDOFF", "source": {"title": "HANDOFF", "labels": {"type": "HANDOFF"}}},
    ]

    monkeypatch.setattr(
        memory,
        "context",
        lambda q, **kwargs: {
            "context": "- TTL=0 fails cache hit test\n- Keep full region in compliance",
            "empty": False,
            "memories": sample_memories[:2],
            "request_id": "req_ctx_1",
        },
    )
    monkeypatch.setattr(memory, "list_memories", lambda **kwargs: sample_memories)
    monkeypatch.setattr(
        memory,
        "recall",
        lambda **kwargs: {
            "briefing": "Where things stand: compliance overwrite fixed; avoid changing cache/store.py TTL.",
            "now": ["Skip cache/store.py expires_at"],
            "request_id": "req_br_1",
        },
    )
    monkeypatch.setattr(memory, "last_request_id", lambda: "req_list_1")

    corrected_calls = []
    monkeypatch.setattr(
        memory,
        "correct_memory",
        lambda mid, text, **kwargs: corrected_calls.append((mid, text, kwargs)) or {"id": mid, "text": text, "request_id": "req_cor_1"},
    )
    forgotten_calls = []
    monkeypatch.setattr(
        memory,
        "forget",
        lambda **kwargs: forgotten_calls.append(kwargs) or {"deleted": "memory", "request_id": "req_del_1"},
    )

    client = TestClient(app)
    html_res = client.get("/")
    assert html_res.status_code == 200
    assert "What does the team remember?" in html_res.text
    assert "Fresh Agent Briefing" in html_res.text
    assert "Dead Ends Skipped" in html_res.text
    assert "Minutes Saved" in html_res.text
    assert "Session Handoff Panel" in html_res.text

    state_res = client.get("/api/state")
    assert state_res.status_code == 200
    data = state_res.json()
    assert len(data["grouped"]["DEAD_END"]) == 1
    assert len(data["grouped"]["WORKING_FIX"]) == 1
    assert len(data["handoffs"]) == 1
    assert "compliance overwrite fixed" in data["briefing_text"]
    assert data["counters"]["dead_ends_skipped_total"] == 1
    assert data["counters"]["minutes_saved"] == 1.5
    assert data["measurements"]["comparisons"][0]["headline"] == "1 fewer attempts, 1.50 minutes saved"

    cor_res = client.post("/api/memories/2/correct", json={"text": "Updated fix", "space": "team_continuum"})
    assert cor_res.status_code == 200
    assert corrected_calls == [(2, "Updated fix", {"space": "team_continuum"})]

    del_res = client.delete("/api/memories/1?space=team_continuum")
    assert del_res.status_code == 200
    assert forgotten_calls == [{"memory_id": 1, "space": "team_continuum"}]
