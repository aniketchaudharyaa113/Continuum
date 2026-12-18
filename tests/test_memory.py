"""Integration and guardrail tests for memory.py against a disposable Geniffy test space."""
from __future__ import annotations

import logging
import uuid

import pytest

import memory


def test_space_validation_rejects_empty_space() -> None:
    with pytest.raises(ValueError, match="non-empty space"):
        memory.space_for("")
    with pytest.raises(ValueError, match="non-empty space"):
        memory.space_for("   ")


def test_remember_rejects_invalid_type_and_secrets() -> None:
    with pytest.raises(ValueError, match="Unsupported note_type"):
        memory.remember("GUESS", "something", space="test_validation_only")

    fake_token = "gnf_" + "live_" + "fake_test_only_0000"
    with pytest.raises(ValueError, match="secret"):
        memory.remember(
            "DECISION",
            f"Do not save {fake_token} into memory",
            space="test_validation_only",
        )


def test_live_write_wait_briefing_and_erase_test_space(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Write typed notes to an ephemeral space, wait for learning, verify briefing, then erase."""
    caplog.set_level(logging.INFO, logger="continuum.memory")
    test_space = f"test_continuum_{uuid.uuid4().hex[:10]}"
    unique_token = f"invoice_key_{uuid.uuid4().hex[:8]}"

    try:
        # 1. Write typed notes and wait for Geniffy learning to complete.
        dead_end_res = memory.remember(
            "DEAD_END",
            f"Retrying webhook delivery twice does not fix {unique_token} duplicate billing.",
            project="continuum_test",
            wait=True,
            space=test_space,
        )
        assert dead_end_res["status"] == "learned", dead_end_res
        assert dead_end_res["note_type"] == "DEAD_END"
        assert dead_end_res["request_id"]

        decision_res = memory.remember(
            "DECISION",
            f"All cache keys for {unique_token} must uppercase currency codes before hashing.",
            project="continuum_test",
            wait=True,
            space=test_space,
        )
        assert decision_res["status"] == "learned", decision_res

        handoff_res = memory.handoff(
            done=f"Verified dead end on webhook retries for {unique_token}.",
            next=f"Normalize currency code casing in {unique_token} cache builder.",
            broken="Duplicate billing test still fails when lowercase usd is passed.",
            project="continuum_test",
            wait=True,
            space=test_space,
        )
        assert handoff_res["status"] == "learned", handoff_res

        # 2. Briefing (recall) finds what was learned.
        briefing_text = memory.recall(
            cue=f"Fix {unique_token} duplicate billing and cache currency casing",
            project="continuum_test",
            space=test_space,
        )
        assert briefing_text.strip(), "Expected non-empty briefing after learning completed"
        assert (
            unique_token in briefing_text
            or "webhook" in briefing_text.lower()
            or "currency" in briefing_text.lower()
        ), f"Briefing did not include learned notes:\n{briefing_text}"

        # 3. Context finds grounded facts.
        ctx = memory.context(
            f"What was decided about {unique_token} currency codes?",
            full=True,
            space=test_space,
        )
        assert isinstance(ctx, dict)
        assert ctx["empty"] is False
        assert len(ctx["memories"]) >= 1

        # 4. search_dead_ends matches the recorded dead end and ignores unrelated fixes.
        dead_hits = memory.search_dead_ends(
            f"Retry webhook delivery twice for {unique_token}",
            project="continuum_test",
            space=test_space,
        )
        assert len(dead_hits) >= 1, f"Expected DEAD_END match, got {dead_hits}"

        unrelated_hits = memory.search_dead_ends(
            "Upgrade PostgreSQL connection pool max_overflow setting",
            project="continuum_test",
            space=test_space,
        )
        assert unrelated_hits == [], f"Unexpected dead-end false positive: {unrelated_hits}"

        # 5. Correct a learned memory.
        memories = memory.list_memories(space=test_space)
        assert len(memories) >= 1
        target_id = memories[0]["id"]
        corrected = memory.correct_memory(
            target_id,
            f"Corrected note for {unique_token}: uppercase ISO-4217 currency codes in cache key.",
            space=test_space,
        )
        assert corrected is not None

        # 6. Verify X-Request-ID was logged on real calls.
        assert any("X-Request-ID=" in rec.message for rec in caplog.records)
        assert memory.last_request_id()
    finally:
        # 7. Always erase the ephemeral test space.
        erased = memory.forget(space_name=test_space)
        assert erased.get("space") == test_space

    # Confirm erased space no longer returns the test briefing.
    post_erase_briefing = memory.recall(
        cue=f"Fix {unique_token}",
        project="continuum_test",
        space=test_space,
    )
    assert post_erase_briefing == ""
