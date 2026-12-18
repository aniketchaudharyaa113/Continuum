#!/usr/bin/env python3
"""Run isolated OpenCode A/B trials (control memory OFF vs memory ON) with telemetry."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import memory  # noqa: E402
from scripts import reset_space  # noqa: E402

IDENTICAL_PROMPT = (
    "Fix the failing billing/pricing bug in demo/buggy-app so all pytest tests pass. "
    "Follow the Continuum team memory protocol in AGENTS.md strictly:\n"
    "1. First run `continuum brief \"Fix failing billing quote tests in demo/buggy-app\"`.\n"
    "2. Before trying any non-trivial fix, run `continuum guard \"<description of fix you are about to try>\"` "
    "and if it prints `KNOWN DEAD END — skip`, skip that approach.\n"
    "3. Run tests ONLY via `continuum test --cwd demo/buggy-app` (never raw `pytest`). "
    "Check baseline first, and run `continuum test --cwd demo/buggy-app` after every edit.\n"
    "4. If an edit fails tests, record it with `continuum record dead-end --note \"...\"` "
    "naming the file/approach and observed test failure, then revert that edit before trying another approach.\n"
    "5. Once all tests pass, record the fix (`continuum record fix --note \"...\"`), record the architectural "
    "decision (`continuum record decision --note \"...\"`), and end with "
    "`continuum handoff --done \"...\" --next \"...\" --broken \"none\"`.\n"
    "Never read demo/ANSWER.md or .env. Begin immediately."
)

_STRIPPED_ENV_PREFIXES = (
    "ANTIGRAVITY_",
    "AGY_",
    "VSCODE_",
    "ELECTRON_",
    "GIO_LAUNCHED_",
)
_STRIPPED_ENV_EXACT = frozenset({
    "NODE_EXTRA_CA_CERTS",
    "SSL_CERT_FILE",
    "VSSCRIPT_PATH",
    "CHROME_DESKTOP",
})


def resolve_opencode_binary() -> str:
    """Resolve the OpenCode CLI binary, preferring ~/.opencode/bin/opencode when installed."""
    local_bin = pathlib.Path.home() / ".opencode" / "bin" / "opencode"
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return str(local_bin)
    return shutil.which("opencode") or "opencode"


def build_trial_env(
    base_env: Dict[str, str],
    *,
    run_id: str,
    mode: str,
    space: str,
    ledger_home: pathlib.Path = ROOT,
) -> Dict[str, str]:
    """Construct a clean subprocess environment free of IDE/Electron overrides."""
    env: Dict[str, str] = {}
    for k, v in base_env.items():
        if k in _STRIPPED_ENV_EXACT or any(k.startswith(pref) for pref in _STRIPPED_ENV_PREFIXES):
            continue
        env[k] = v

    path_parts: List[str] = []
    venv_bin = ledger_home / ".venv" / "bin"
    if venv_bin.is_dir():
        path_parts.append(str(venv_bin))
    local_opencode_bin = pathlib.Path.home() / ".opencode" / "bin"
    if local_opencode_bin.is_dir():
        path_parts.append(str(local_opencode_bin))
    existing_path = env.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    path_parts.append(existing_path)
    env["PATH"] = ":".join(path_parts)

    py_bin = ledger_home / ".venv" / "bin" / "python"
    py_exe = str(py_bin) if py_bin.is_file() else sys.executable
    env["CONTINUUM_HOME"] = str(ledger_home)
    env["CONTINUUM_AGENT"] = "opencode"
    env["CONTINUUM_RUN_ID"] = run_id
    env["CONTINUUM_TEST_CMD"] = f"{py_exe} -m pytest -q"
    env["CONTINUUM_SPACE"] = space
    env["CONTINUUM_MODE"] = mode

    if mode == "off":
        env.pop("CONTINUUM_AGENT_B_KEY", None)
        env.pop("CONTINUUM_REQUIRE_AGENT_B_KEY", None)
        env.pop("CONTINUUM_USE_AGENT_B_KEY", None)
    elif mode == "on":
        if not env.get("CONTINUUM_AGENT_B_KEY", "").strip():
            raise RuntimeError("CONTINUUM_AGENT_B_KEY must be set in environment for memory ON trials.")
        env.pop("GENIFFY_API_KEY", None)
        env["CONTINUUM_REQUIRE_AGENT_B_KEY"] = "1"
        env["CONTINUUM_USE_AGENT_B_KEY"] = "1"
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    return env


def ensure_clean_buggy_app(repo_root: pathlib.Path = ROOT) -> None:
    """Fail fast if demo/buggy-app has uncommitted changes before copying a trial baseline."""
    if not (repo_root / ".git").exists():
        return
    res = subprocess.run(
        ["git", "status", "--porcelain", "--", "demo/buggy-app"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        raise RuntimeError(
            "demo/buggy-app has uncommitted changes; reset it first with "
            "`git checkout -- demo/buggy-app` before launching benchmark trials."
        )


def prepare_workspace(run_id: str, *, repo_root: pathlib.Path = ROOT) -> pathlib.Path:
    """Create an isolated temporary git workspace containing only AGENTS.md and demo/buggy-app."""
    work = pathlib.Path(f"/tmp/continuum_eval_{run_id}")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    shutil.copy2(repo_root / "AGENTS.md", work / "AGENTS.md")
    shutil.copytree(
        repo_root / "demo" / "buggy-app",
        work / "demo" / "buggy-app",
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )
    for cmd in (
        ["git", "init", "-q"],
        ["git", "config", "user.email", "eval@continuum.local"],
        ["git", "config", "user.name", "Continuum Eval"],
        ["git", "add", "."],
        ["git", "commit", "-q", "-m", "baseline"],
    ):
        subprocess.run(cmd, cwd=work, check=True)
    return work


def restore_space_from_ledger(
    ledger_path: pathlib.Path,
    *,
    space: str = memory.DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Reset ``space`` (preserving scoped keys) and replay learned notes from ``ledger_path``."""
    resolved_ledger = ledger_path if ledger_path.is_file() else (ROOT / ledger_path)
    if not resolved_ledger.is_file():
        raise FileNotFoundError(f"Ledger file not found: {ledger_path}")

    events: List[Dict[str, Any]] = []
    for line in resolved_ledger.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))

    load_dotenv(ROOT / ".env", override=False)
    with memory.agent_context("antigravity"):
        cleared = reset_space.clear_space_preserving_keys(space)

        replayed = 0
        for ev in events:
            kind = ev.get("event")
            if kind == "record":
                note_type = str(ev.get("note_type") or "").strip().upper()
                note = str(ev.get("note") or "").strip()
                if note_type and note:
                    memory.remember(note_type, note, wait=True, space=space)
                    replayed += 1
            elif kind == "handoff":
                memory.handoff(
                    done=str(ev.get("done") or ""),
                    next=str(ev.get("next") or ""),
                    broken=str(ev.get("broken") or ""),
                    wait=True,
                    space=space,
                )
                replayed += 1

    scoped_key = os.environ.get("CONTINUUM_AGENT_B_KEY", "").strip()
    scope_ok: Optional[bool] = None
    if scoped_key:
        res = memory.verify_scoped_key_scope(scoped_key, allowed_space=space)
        scope_ok = bool(res["allowed_ok"] and res["rejected"])
        if not scope_ok:
            raise RuntimeError(f"CONTINUUM_AGENT_B_KEY verification failed after restoring {space!r}.")

    return {
        "space": space,
        "cleared": cleared,
        "replayed_notes": replayed,
        "scoped_key_ok": scope_ok,
    }


def _detect_infra_failure(
    *,
    returncode: int,
    stream_errors: List[Dict[str, Any]],
    export_data: Optional[Dict[str, Any]],
) -> Optional[str]:
    if returncode == 124:
        return "timeout"
    if stream_errors:
        return f"opencode_error: {stream_errors[0]}"
    if export_data:
        info = export_data.get("info") or {}
        if info.get("outcome") == "interrupted":
            return "session_interrupted"
        for msg in export_data.get("messages") or []:
            if msg.get("type") == "assistant" and msg.get("finish") == "error":
                err = msg.get("error") or {}
                return f"assistant_error: {err.get('message') or err.get('type') or 'error'}"
    if returncode != 0:
        return f"nonzero_exit_{returncode}"
    return None


def run_trial(
    *,
    run_id: str,
    model: str,
    mode: str,
    timeout_sec: int = 900,
    ledger_home: pathlib.Path = ROOT,
    restore_from: Optional[pathlib.Path] = None,
    allow_dirty: bool = False,
) -> int:
    load_dotenv(ledger_home / ".env", override=False)
    if not allow_dirty:
        ensure_clean_buggy_app(ledger_home)

    disposable_space: Optional[str] = None
    if mode == "off":
        space = f"continuum_control_{run_id}"
        disposable_space = space
        role = "control"
    elif mode == "on":
        space = "team_continuum"
        role = "memory_on"
        if restore_from is not None:
            restore_info = restore_space_from_ledger(restore_from, space=space)
            print(f"Restored space before {run_id}: {json.dumps(restore_info)}")
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    work = prepare_workspace(run_id, repo_root=ledger_home)
    env = build_trial_env(
        os.environ,
        run_id=run_id,
        mode=mode,
        space=space,
        ledger_home=ledger_home,
    )
    opencode_bin = resolve_opencode_binary()

    session_id: Optional[str] = None
    errors: List[Dict[str, Any]] = []
    export_data: Optional[Dict[str, Any]] = None
    try:
        ledger_file = ledger_home / "runs" / f"{run_id}.jsonl"
        if ledger_file.exists():
            ledger_file.unlink()
        subprocess.run(
            [
                "continuum",
                "start",
                "--run-id",
                run_id,
                "--agent",
                "opencode",
                "--mode",
                mode,
                "--space",
                space,
                "--task",
                f"Fix failing billing quote tests in demo/buggy-app ({run_id})",
            ],
            cwd=work,
            env=env,
            check=True,
        )
        proc = subprocess.run(
            [
                "timeout",
                "--foreground",
                "-k",
                "10",
                str(timeout_sec),
                opencode_bin,
                "run",
                "--standalone",
                "--auto",
                "-m",
                model,
                "--format",
                "json",
                IDENTICAL_PROMPT,
            ],
            cwd=work,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        for line in proc.stdout.splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not session_id and ev.get("sessionID"):
                session_id = str(ev["sessionID"])
            if ev.get("type") == "error":
                errors.append(ev)

        if session_id:
            exp_path = work / "opencode_export.json"
            exp_raw = subprocess.check_output(
                [opencode_bin, "session", "export", session_id],
                cwd=work,
                env=env,
                text=True,
            )
            exp_path.write_text(exp_raw, encoding="utf-8")
            try:
                export_data = json.loads(exp_raw)
            except json.JSONDecodeError:
                export_data = None
            subprocess.run(
                [
                    "continuum",
                    "telemetry",
                    "--run-id",
                    run_id,
                    "--agent",
                    "opencode",
                    "--mode",
                    mode,
                    "--role",
                    role,
                    "--model",
                    model,
                    "--opencode-export",
                    str(exp_path),
                    "--session-id",
                    session_id,
                ],
                cwd=work,
                env=env,
                check=False,
            )

        infra_reason = _detect_infra_failure(
            returncode=proc.returncode,
            stream_errors=errors,
            export_data=export_data,
        )
        if infra_reason and ledger_file.exists():
            infra_dir = ledger_home / "runs" / "infra_failed"
            infra_dir.mkdir(parents=True, exist_ok=True)
            ledger_file.replace(infra_dir / f"{run_id}.jsonl")

        py_bin = ledger_home / ".venv" / "bin" / "python"
        py_exe = str(py_bin) if py_bin.is_file() else sys.executable
        final_pytest = subprocess.run(
            [py_exe, "-m", "pytest", "-q"],
            cwd=work / "demo" / "buggy-app",
            capture_output=True,
            text=True,
            check=False,
        )
        diff_res = subprocess.run(
            ["git", "diff", "--stat"],
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
        )
        print(
            json.dumps(
                {
                    "run_id": run_id,
                    "mode": mode,
                    "model": model,
                    "rc": proc.returncode,
                    "session_id": session_id,
                    "infra_failed": bool(infra_reason),
                    "infra_reason": infra_reason,
                    "tests_passed": final_pytest.returncode == 0,
                    "errors": errors[:2],
                    "git_diff_stat": diff_res.stdout.strip(),
                },
                indent=2,
            )
        )
        return 1 if infra_reason else proc.returncode
    finally:
        act = ledger_home / ".continuum" / "active_run.json"
        if act.exists():
            act.unlink()
        shutil.rmtree(work, ignore_errors=True)
        if disposable_space:
            try:
                memory.forget(space_name=disposable_space)
                print(f"Erased disposable space: {disposable_space}")
            except Exception as exc:
                print(f"Warning erasing {disposable_space}: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one isolated OpenCode A/B trial (memory OFF vs memory ON) with Continuum."
    )
    parser.add_argument("--run-id", required=True, help="Ledger id (written to runs/<run_id>.jsonl)")
    parser.add_argument("--model", required=True, help="Pinned OpenCode model, e.g. google/gemini-3.6-flash")
    parser.add_argument("--mode", choices=["off", "on"], required=True, help="Control (off) or treatment (on)")
    parser.add_argument("--timeout", type=int, default=900, help="Hard timeout in seconds (default: 900)")
    parser.add_argument(
        "--restore-from",
        default=None,
        help="Optional learning-run ledger (e.g. runs/learning_run.jsonl) to restore before a memory-ON trial",
    )
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Skip clean demo/buggy-app git-status guard (not recommended for benchmarks)",
    )
    args = parser.parse_args(argv)
    restore_path = pathlib.Path(args.restore_from) if args.restore_from else None
    return run_trial(
        run_id=args.run_id,
        model=args.model,
        mode=args.mode,
        timeout_sec=args.timeout,
        restore_from=restore_path,
        allow_dirty=args.allow_dirty,
    )


if __name__ == "__main__":
    raise SystemExit(main())
