"""Reset the team_continuum Geniffy space cleanly (requires explicit --yes confirmation).

Calls memory.forget_space() to erase existing sources and memories in the target
space, then verifies via memory.recall() and memory.list_memories() that the space
is cleanly recreated/initialized empty. Never reads or prints API keys or .env.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import memory  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Erase and recreate the shared Continuum Geniffy space."
    )
    parser.add_argument(
        "--space",
        default=memory.DEFAULT_SPACE,
        help="Target Geniffy space to reset (default: team_continuum)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Required confirmation flag to erase and reinitialize the space.",
    )
    parser.add_argument(
        "--preserve-keys",
        action="store_true",
        help=(
            "Delete all sources and memories individually instead of calling forget_space(), "
            "preserving existing space-scoped API keys such as CONTINUUM_AGENT_B_KEY."
        ),
    )
    return parser


def clear_space_preserving_keys(space: str) -> dict[str, int]:
    """Delete all sources and memories in ``space`` without revoking scoped keys."""
    target = memory._validate_space_name(space)
    deleted_sources = 0
    deleted_memories = 0

    while True:
        sources = memory.list_sources(limit=100, space=target)
        if not sources:
            break
        progressed = False
        for src in sources:
            sid = src.get("source_id")
            if sid:
                memory.forget(source_id=str(sid), space=target)
                deleted_sources += 1
                progressed = True
        if not progressed:
            break

    while True:
        mems = memory.list_memories(limit=100, space=target)
        if not mems:
            break
        progressed = False
        for item in mems:
            mid = item.get("id")
            if mid is not None:
                memory.forget(memory_id=int(mid), space=target)
                deleted_memories += 1
                progressed = True
        if not progressed:
            break

    return {
        "deleted_sources": deleted_sources,
        "deleted_memories": deleted_memories,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.yes:
        print(
            f"Refusing to reset space {args.space!r} without explicit --yes confirmation.",
            file=sys.stderr,
        )
        return 2

    target = memory._validate_space_name(args.space)
    if args.preserve_keys:
        counts = clear_space_preserving_keys(target)
        req_id = memory.last_request_id() or "-"
    else:
        erased = memory.forget_space(target)
        counts = None
        req_id = erased.get("request_id") or "-"
    brief = memory.recall(cue="initialization check", space=target, full=True)
    remaining = memory.list_memories(limit=20, space=target)
    if remaining:
        print(
            f"Warning: {len(remaining)} memories still present in {target!r} after reset.",
            file=sys.stderr,
        )
        return 1

    briefing_len = len(str((brief or {}).get("briefing") or "")) if isinstance(brief, dict) else 0
    extra = (
        f", deleted_sources={counts['deleted_sources']}, deleted_memories={counts['deleted_memories']}"
        if counts is not None
        else ""
    )
    print(
        f"Reset complete for space={target!r}: "
        f"erased_request_id={req_id}{extra}, "
        f"remaining_memories={len(remaining)}, briefing_chars={briefing_len}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
