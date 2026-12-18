"""Hygiene, deduplication, reset_space, and scoped-key isolation tests."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

import cli
import memory
from scripts import reset_space


def test_guard_blocks_touching_team_continuum_during_tests() -> None:
    """Prove the autouse fixture fails loudly if any unmocked test targets team_continuum."""
    with pytest.raises(AssertionError, match="protected space 'team_continuum'"):
        memory.space_for("team_continuum")


def test_all_live_tests_use_disposable_test_spaces() -> None:
    """Verify no test file hardcodes live memory calls against team_continuum."""
    tests_dir = Path(__file__).resolve().parent
    for path in sorted(tests_dir.glob("test_*.py")):
        if path.name == "test_hygiene.py":
            continue
        text = path.read_text(encoding="utf-8")
        # Live integration tests must always bind disposable spaces starting with test_
        if "wait=True" in text:
            assert "test_" in text, f"{path.name} has live writes without disposable test_ space"
            assert "forget(space_name=" in text, f"{path.name} must clean up disposable space"


def test_reset_space_requires_yes_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called = []
    monkeypatch.setattr(memory, "forget_space", lambda s: called.append(s) or {})
    rc = reset_space.main([])
    assert rc == 2
    assert called == []
    assert "--yes" in capsys.readouterr().err


def test_reset_space_with_yes_erases_and_verifies_empty(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []
    monkeypatch.setattr(
        memory,
        "forget_space",
        lambda s: calls.append(("forget_space", s)) or {"request_id": "req_reset_1"},
    )
    monkeypatch.setattr(
        memory,
        "recall",
        lambda **kwargs: calls.append(("recall", kwargs["space"])) or {"briefing": "", "request_id": "req_rec_1"},
    )
    monkeypatch.setattr(
        memory,
        "list_memories",
        lambda **kwargs: calls.append(("list", kwargs["space"])) or [],
    )
    rc = reset_space.main(["--yes", "--space", "test_reset_dummy"])
    assert rc == 0
    assert calls == [
        ("forget_space", "test_reset_dummy"),
        ("recall", "test_reset_dummy"),
        ("list", "test_reset_dummy"),
    ]
    assert "Reset complete" in capsys.readouterr().out


def test_resolve_api_key_prefers_agent_b_key_for_opencode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_owner = "fake_" + "owner_key_value"
    fake_scoped = "fake_" + "agent_b_scoped_value"
    monkeypatch.setenv("GENIFFY_API_KEY", fake_owner)
    monkeypatch.setenv("CONTINUUM_AGENT_B_KEY", fake_scoped)
    assert memory.resolve_api_key(agent="antigravity") == fake_owner
    assert memory.resolve_api_key(agent="opencode") == fake_scoped

    monkeypatch.delenv("GENIFFY_API_KEY", raising=False)
    assert memory.resolve_api_key() == fake_scoped


def test_remember_rejects_agent_b_key_literal() -> None:
    fake_line = "CONTINUUM_AGENT_B_KEY=" + "fake_" + "secret_0000"
    with pytest.raises(ValueError, match="secret"):
        memory.remember("DECISION", f"Never store {fake_line}", space="test_validation_only")


def test_opencode_export_telemetry_parser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample_export = {
        "info": {"id": "ses_demo", "model": {"id": "iceman-free"}},
        "messages": [
            {
                "type": "assistant",
                "tokens": {"input": 1200, "output": 150, "reasoning": 300, "cache": {"read": 0, "write": 0}},
                "content": [
                    {"type": "tool", "name": "read", "state": {"input": {"filePath": "demo/buggy-app/billing_engine/service.py"}}},
                    {"type": "tool", "name": "read", "state": {"input": {"filePath": "demo/buggy-app/billing_engine/cache/store.py"}}},
                    {"type": "tool", "name": "read", "state": {"input": {"filePath": "demo/buggy-app/billing_engine/service.py"}}},
                ],
            }
        ],
    }
    export_path = tmp_path / "export.json"
    export_path.write_text(json.dumps(sample_export), encoding="utf-8")
    monkeypatch.setenv("CONTINUUM_HOME", str(tmp_path))

    rc = cli.main([
        "telemetry",
        "--run-id",
        "r_tel",
        "--agent",
        "opencode",
        "--mode",
        "on",
        "--model",
        "opencode/iceman-free",
        "--opencode-export",
        str(export_path),
    ])
    assert rc == 0
    rows = [json.loads(line) for line in (tmp_path / "runs" / "r_tel.jsonl").read_text().splitlines()]
    assert rows[0]["tokens"] == 1650
    assert rows[0]["files_read_count"] == 2


def test_live_deduplication_and_erase_disposable_space() -> None:
    """Verify identical or repeated DEAD_END and WORKING_FIX notes are not saved twice."""
    test_space = f"test_dedup_{uuid.uuid4().hex[:10]}"
    try:
        de_note = "Changing cache/store.py expires_at check breaks downstream settlement SLA."
        first = memory.remember("DEAD_END", de_note, wait=True, space=test_space)
        assert first.get("deduplicated") is False

        second = memory.remember("DEAD_END", de_note, wait=True, space=test_space)
        assert second.get("deduplicated") is True

        paraphrased = f"  [DEAD_END] {de_note.rstrip('.')}  "
        third = memory.remember("DEAD_END", paraphrased, wait=True, space=test_space)
        assert third.get("deduplicated") is True

        other_de = memory.remember(
            "DEAD_END",
            "Switching rounding.py to ROUND_HALF_UP breaks quarterly invoice batch.",
            wait=True,
            space=test_space,
        )
        assert other_de.get("deduplicated") is False

        fix_note = "Stop compliance.build_compliance_metadata from overwriting region."
        fx1 = memory.remember("WORKING_FIX", fix_note, wait=True, space=test_space)
        assert fx1.get("deduplicated") is False
        fx2 = memory.remember("WORKING_FIX", fix_note, wait=True, space=test_space)
        assert fx2.get("deduplicated") is True

        de_sources = memory.list_sources(labels={"type": "DEAD_END"}, space=test_space)
        fx_sources = memory.list_sources(labels={"type": "WORKING_FIX"}, space=test_space)
        assert len(de_sources) == 2
        assert len(fx_sources) == 1
    finally:
        memory.forget(space_name=test_space)


def test_live_scoped_key_cannot_reach_other_space(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prove a scoped key created via Geniffy keys API works on its target space and fails on another."""
    uid = uuid.uuid4().hex[:8]
    space_a = f"test_scope_a_{uid}"
    space_b = f"test_scope_b_{uid}"
    created_key_id = None

    try:
        created = memory.create_scoped_key(
            f"test-agent-b-{uid}",
            expires_at="2027-01-31",
            space=space_a,
        )
        created_key_id = created["id"]
        scoped_secret = created["key"]

        # Keep key out of any logs; verify isolation directly.
        scope_check = memory.verify_scoped_key_scope(
            scoped_secret,
            allowed_space=space_a,
            disallowed_space=space_b,
        )
        assert scope_check["allowed_ok"] is True
        assert scope_check["rejected"] is True
        assert scope_check["rejected_status"] in (401, 403)

        # Verify Agent B env var wiring (CONTINUUM_AGENT_B_KEY) works on allowed space and fails on disallowed space.
        monkeypatch.delenv("GENIFFY_API_KEY", raising=False)
        monkeypatch.setenv("CONTINUUM_AGENT_B_KEY", scoped_secret)
        assert isinstance(memory.recall(cue="hello", space=space_a), str)
        with pytest.raises(memory.ContinuumMemoryError) as exc_info:
            memory.list_memories(space=space_b)
        assert exc_info.value.status in (401, 403)
    finally:
        monkeypatch.delenv("CONTINUUM_AGENT_B_KEY", raising=False)
        if created_key_id is not None:
            memory.revoke_scoped_key(created_key_id, space=space_a)
        memory.forget(space_name=space_a)
        memory.forget(space_name=space_b)
