"""Unit tests for scripts/run_ab.py and reset_space --preserve-keys."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import memory
from scripts import reset_space, run_ab


def test_build_trial_env_strips_ide_vars_and_isolates_keys(tmp_path: Path) -> None:
    base = {
        "PATH": "/usr/bin:/bin",
        "HOME": "/home/tester",
        "ANTIGRAVITY_AGENT": "1",
        "VSCODE_PID": "999",
        "ELECTRON_RUN_AS_NODE": "1",
        "NODE_EXTRA_CA_CERTS": "/tmp/cert.pem",
        "SSL_CERT_FILE": "/tmp/ca.pem",
        "GENIFFY_API_KEY": "fake_" + "owner",
        "CONTINUUM_AGENT_B_KEY": "fake_" + "scoped",
    }
    off_env = run_ab.build_trial_env(base, run_id="c1", mode="off", space="continuum_control_c1", ledger_home=tmp_path)
    assert "ANTIGRAVITY_AGENT" not in off_env
    assert "VSCODE_PID" not in off_env
    assert "ELECTRON_RUN_AS_NODE" not in off_env
    assert "NODE_EXTRA_CA_CERTS" not in off_env
    assert "SSL_CERT_FILE" not in off_env
    assert "CONTINUUM_AGENT_B_KEY" not in off_env
    assert off_env["CONTINUUM_MODE"] == "off"

    on_env = run_ab.build_trial_env(base, run_id="t1", mode="on", space="team_continuum", ledger_home=tmp_path)
    assert "GENIFFY_API_KEY" not in on_env
    assert on_env["CONTINUUM_AGENT_B_KEY"] == ("fake_" + "scoped")
    assert on_env["CONTINUUM_REQUIRE_AGENT_B_KEY"] == "1"
    assert on_env["CONTINUUM_USE_AGENT_B_KEY"] == "1"
    assert on_env["CONTINUUM_MODE"] == "on"


def test_prepare_workspace_excludes_answer_md_and_dotenv(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "demo" / "buggy-app" / "tests").mkdir(parents=True)
    (repo / "AGENTS.md").write_text("# agents", encoding="utf-8")
    (repo / "demo" / "ANSWER.md").write_text("SECRET ANSWER", encoding="utf-8")
    (repo / ".env").write_text("GENIFFY_API_KEY=fake_val\n", encoding="utf-8")
    (repo / "demo" / "buggy-app" / "tests" / "test_x.py").write_text("def test_x(): pass\n", encoding="utf-8")

    rid = "unit_test_isolated_ws"
    work = run_ab.prepare_workspace(rid, repo_root=repo)
    try:
        assert (work / "AGENTS.md").is_file()
        assert (work / "demo" / "buggy-app" / "tests" / "test_x.py").is_file()
        assert not (work / "demo" / "ANSWER.md").exists()
        assert not (work / ".env").exists()
        assert (work / ".git").is_dir()
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)


def test_reset_space_preserve_keys_and_restore_from_ledger(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = []
    ledger = tmp_path / "learning.jsonl"
    ledger.write_text(
        "\n".join(
            [
                json.dumps({"event": "record", "note_type": "DEAD_END", "note": "Dead end 1"}),
                json.dumps({"event": "handoff", "done": "Fixed X", "next": "Verify Y", "broken": "none"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        reset_space,
        "clear_space_preserving_keys",
        lambda space: calls.append(("clear", space)) or {"deleted_sources": 2, "deleted_memories": 4},
    )
    monkeypatch.setattr(
        memory,
        "remember",
        lambda ntype, note, **kw: calls.append(("remember", ntype, note, kw.get("space"))) or {"source_id": "s1"},
    )
    monkeypatch.setattr(
        memory,
        "handoff",
        lambda **kw: calls.append(("handoff", kw.get("done"), kw.get("space"))) or {"source_id": "s2"},
    )
    monkeypatch.setenv("CONTINUUM_AGENT_B_KEY", "fake_" + "scoped")
    monkeypatch.setattr(
        memory,
        "verify_scoped_key_scope",
        lambda key, allowed_space: calls.append(("verify", allowed_space)) or {"allowed_ok": True, "rejected": True},
    )

    res = run_ab.restore_space_from_ledger(ledger, space="test_dummy_space")
    assert res["replayed_notes"] == 2
    assert res["scoped_key_ok"] is True
    assert calls == [
        ("clear", "test_dummy_space"),
        ("remember", "DEAD_END", "Dead end 1", "test_dummy_space"),
        ("handoff", "Fixed X", "test_dummy_space"),
        ("verify", "test_dummy_space"),
    ]
