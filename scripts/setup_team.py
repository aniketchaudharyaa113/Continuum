"""Provision and verify scoped per-teammate Geniffy API keys for team_continuum.

Calls POST https://api.geniffy.com/v1/keys (via memory.create_scoped_key) with
space="team_continuum", prints each scoped key once to stdout, and never logs keys.
Also supports ``--verify-env`` to verify that CONTINUUM_AGENT_B_KEY can access
team_continuum and is rejected from any other space, without printing the key.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import memory  # noqa: E402

REVIEW_URL = "https://geniffy.com/app/skills/review"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create or verify scoped Geniffy API keys in space 'team_continuum'."
    )
    parser.add_argument(
        "names",
        nargs="*",
        help="Teammate or agent key names (e.g. alice bob agent-b-opencode)",
    )
    parser.add_argument(
        "--space",
        default=memory.DEFAULT_SPACE,
        help="Geniffy space to scope keys to (default: team_continuum)",
    )
    parser.add_argument(
        "--expires-at",
        default="2027-01-31",
        help="Expiration date YYYY-MM-DD (default: 2027-01-31)",
    )
    parser.add_argument(
        "--rpm",
        type=int,
        default=None,
        help="Optional requests-per-minute limit (1-600)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the provisioning plan without calling Geniffy",
    )
    parser.add_argument(
        "--verify-env",
        action="store_true",
        help="Verify CONTINUUM_AGENT_B_KEY cannot access another space (never prints the key)",
    )
    parser.add_argument(
        "--disallowed-space",
        default="test_unauthorized_scope_probe",
        help="Secondary space name used to prove scoped-key isolation (with --verify-env)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.verify_env:
        scoped_key = os.environ.get("CONTINUUM_AGENT_B_KEY", "").strip()
        if not scoped_key:
            print(
                "Error: CONTINUUM_AGENT_B_KEY is not set in the environment.",
                file=sys.stderr,
            )
            return 2
        res = memory.verify_scoped_key_scope(
            scoped_key,
            allowed_space=args.space,
            disallowed_space=args.disallowed_space,
        )
        print(
            f"Scoped key isolation check for space={res['allowed_space']!r}: "
            f"allowed_ok={res['allowed_ok']} (X-Request-ID={res['allowed_request_id'] or '-'}), "
            f"blocked_space={res['disallowed_space']!r} rejected={res['rejected']} "
            f"(status={res['rejected_status']}, code={res['rejected_code']}, "
            f"X-Request-ID={res['rejected_request_id'] or '-'})"
        )
        if not res["allowed_ok"] or not res["rejected"]:
            print("Error: Scoped key isolation check failed!", file=sys.stderr)
            return 1
        print(
            'REMINDER: Turn ON "Approve before agents use them" at '
            f"{REVIEW_URL} (geniffy.com/app/skills/review)."
        )
        return 0

    if not args.names:
        parser.error("Provide one or more key names or pass --verify-env.")

    print(f"Provisioning scoped keys for space={args.space!r} (expires_at={args.expires_at})")
    for raw_name in args.names:
        name = raw_name.strip()
        if not name:
            continue
        if args.dry_run:
            print(
                f"[dry-run] Would POST /v1/keys "
                f'{{"space": "{args.space}", "name": "{name}", "expires_at": "{args.expires_at}"}}'
            )
            continue
        try:
            created = memory.create_scoped_key(
                name,
                expires_at=args.expires_at,
                rpm=args.rpm,
                space=args.space,
            )
        except (memory.ContinuumMemoryError, ValueError) as exc:
            print(f"Error creating key for {name!r}: {exc}", file=sys.stderr)
            return 1

        # Print key once directly to stdout; never log or persist it.
        print(
            f"- {created['name']} (id={created['id']}, space={created['space']}, "
            f"expires_at={created['expires_at']}, X-Request-ID={created.get('request_id') or '-'})"
        )
        print(f"  GENIFFY_API_KEY={created['key']}  # shown once, never logged")

    print()
    print(
        'REMINDER: Turn ON "Approve before agents use them" at '
        f"{REVIEW_URL} (geniffy.com/app/skills/review) before sharing keys."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
