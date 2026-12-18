"""Shared pytest fixtures guarding against accidental writes to team_continuum."""
from __future__ import annotations

import os
from typing import Optional

import pytest

import memory


@pytest.fixture(autouse=True)
def guard_against_touching_team_continuum(monkeypatch: pytest.MonkeyPatch):
    """Fail immediately if any test attempts an unmocked Geniffy call on team_continuum."""
    real_space_for = memory.space_for

    def _guarded_space_for(
        space: str = memory.DEFAULT_SPACE,
        *,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: float = 60.0,
        agent: Optional[str] = None,
    ):
        clean = (space or "").strip()
        if clean == memory.DEFAULT_SPACE and os.environ.get("CONTINUUM_ALLOW_DEFAULT_SPACE_IN_TEST") != "1":
            raise AssertionError(
                "Test attempted an unmocked Geniffy operation on protected space "
                "'team_continuum'. Every test must use a disposable 'test_*' space."
            )
        return real_space_for(
            space,
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            agent=agent,
        )

    monkeypatch.setattr(memory, "space_for", _guarded_space_for)
    yield
