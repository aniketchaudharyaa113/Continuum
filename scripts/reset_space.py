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
    return parser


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
    erased = memory.forget_space(target)
    brief = memory.recall(cue="initialization check", space=target, full=True)
    remaining = memory.list_memories(limit=20, space=target)
    if remaining:
        print(
            f"Warning: {len(remaining)} memories still present in {target!r} after reset.",
            file=sys.stderr,
        )
        return 1

    briefing_len = len(str((brief or {}).get("briefing") or "")) if isinstance(brief, dict) else 0
    print(
        f"Reset complete for space={target!r}: "
        f"erased_request_id={erased.get('request_id') or '-'}, "
        f"remaining_memories={len(remaining)}, briefing_chars={briefing_len}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
