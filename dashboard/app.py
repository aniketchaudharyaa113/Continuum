"""FastAPI server for the Continuum dashboard (keeps GENIFFY_API_KEY strictly server-side)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import measure
import memory

DASHBOARD_DIR = Path(__file__).resolve().parent
INDEX_HTML_PATH = DASHBOARD_DIR / "index.html"
DEFAULT_CONTEXT_QUESTION = (
    "What decisions, dead ends, working fixes, and handoffs does the team remember?"
)
DEFAULT_BRIEFING_CUE = "Fix failing billing engine pricing and settlement tests"
TYPE_ORDER = ("DEAD_END", "WORKING_FIX", "DECISION", "HANDOFF", "OTHER")

app = FastAPI(title="Continuum Team Memory Dashboard", version="0.2.0")


class CorrectPayload(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    space: str = Field(default=memory.DEFAULT_SPACE, min_length=1, max_length=128)


def _group_by_type(items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {t: [] for t in TYPE_ORDER}
    for item in items:
        t = str(item.get("type") or "OTHER").upper()
        bucket = t if t in grouped else "OTHER"
        grouped[bucket].append(item)
    return grouped


def _compute_live_counters(measurements: Dict[str, Any]) -> Dict[str, Any]:
    """Compute live ledger KPI counters strictly from runs/*.jsonl measurements."""
    comparisons = list(measurements.get("comparisons") or [])
    runs = list(measurements.get("runs") or [])

    if comparisons:
        primary = comparisons[0]
        dead_ends_skipped = sum(
            int(r.get("dead_ends_skipped") or 0)
            for r in runs
            if r.get("mode") == "on" and r.get("role") != "learning"
        )
        # If median skipped on ON trials is tracked cleanly, also expose median & total.
        median_skipped = primary.get("dead_ends_skipped_on", 0)
        minutes_saved = float(primary.get("minutes_saved") or 0.0)
        fewer_attempts = primary.get("fewer_attempts")
        return {
            "dead_ends_skipped_total": dead_ends_skipped,
            "dead_ends_skipped_median": median_skipped,
            "dead_ends_skipped_note": "Explicit continuum guard dead_end_skip events",
            "minutes_saved": round(minutes_saved, 2),
            "fewer_attempts": fewer_attempts,
            "off_completion": (primary.get("off") or {}).get("completion_display", ""),
            "on_completion": (primary.get("on") or {}).get("completion_display", ""),
            "headline": primary.get("headline", ""),
            "agent": primary.get("agent", ""),
            "model": primary.get("model"),
        }

    total_skipped = sum(int(r.get("dead_ends_skipped") or 0) for r in runs)
    return {
        "dead_ends_skipped_total": total_skipped,
        "dead_ends_skipped_median": 0,
        "minutes_saved": 0.0,
        "fewer_attempts": None,
        "headline": "Awaiting paired OFF vs ON runs in runs/*.jsonl",
        "agent": "",
        "model": None,
    }


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(INDEX_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/api/state")
def get_state(
    space: str = Query(default=memory.DEFAULT_SPACE, min_length=1, max_length=128),
    q: str = Query(default=DEFAULT_CONTEXT_QUESTION, min_length=1, max_length=2000),
    cue: str = Query(default=DEFAULT_BRIEFING_CUE, min_length=1, max_length=2000),
) -> Dict[str, Any]:
    runs_dir_env = os.environ.get("CONTINUUM_RUNS_DIR", "").strip()
    runs_dir = Path(runs_dir_env) if runs_dir_env else None
    measurements = measure.get_measurement_payload(runs_dir)
    counters = _compute_live_counters(measurements)

    memory_error: Optional[str] = None
    context_text = ""
    context_empty = True
    context_memories: List[Dict[str, Any]] = []
    all_memories: List[Dict[str, Any]] = []
    briefing_text = ""
    briefing_now: List[Dict[str, Any]] = []
    request_ids: List[str] = []

    try:
        ctx = memory.context(q, limit=50, full=True, space=space)
        assert isinstance(ctx, dict)
        context_text = str(ctx.get("context") or "")
        context_empty = bool(ctx.get("empty", True))
        context_memories = list(ctx.get("memories") or [])
        if ctx.get("request_id"):
            request_ids.append(str(ctx["request_id"]))

        all_memories = memory.list_memories(limit=100, space=space)
        if memory.last_request_id():
            request_ids.append(str(memory.last_request_id()))

        brief = memory.recall(cue=cue, space=space, full=True)
        if isinstance(brief, dict):
            briefing_text = str(brief.get("briefing") or "")
            briefing_now = list(brief.get("now") or [])
            if brief.get("request_id"):
                request_ids.append(str(brief["request_id"]))
        elif isinstance(brief, str):
            briefing_text = brief
    except (memory.ContinuumMemoryError, ValueError) as exc:
        memory_error = str(exc)

    by_id: Dict[int, Dict[str, Any]] = {}
    ordered_items: List[Dict[str, Any]] = []
    for item in context_memories:
        item_copy = dict(item)
        item_copy["from_context"] = True
        mid = item_copy.get("id")
        if mid is not None:
            by_id[int(mid)] = item_copy
        ordered_items.append(item_copy)

    for item in all_memories:
        mid = item.get("id")
        if mid is not None and int(mid) not in by_id:
            item_copy = dict(item)
            item_copy["from_context"] = False
            by_id[int(mid)] = item_copy
            ordered_items.append(item_copy)

    grouped = _group_by_type(ordered_items)
    handoffs = grouped.get("HANDOFF", [])

    return {
        "space": space,
        "question": q,
        "briefing_cue": cue,
        "briefing_text": briefing_text,
        "briefing_now": briefing_now,
        "context_text": context_text,
        "context_empty": context_empty,
        "grouped": grouped,
        "handoffs": handoffs,
        "measurements": measurements,
        "counters": counters,
        "memory_error": memory_error,
        "request_ids": request_ids,
    }


@app.post("/api/memories/{memory_id}/correct")
def api_correct_memory(memory_id: int, payload: CorrectPayload) -> Dict[str, Any]:
    try:
        res = memory.correct_memory(memory_id, payload.text, space=payload.space)
        return {"ok": True, "memory_id": memory_id, "result": res, "request_id": res.get("request_id")}
    except (memory.ContinuumMemoryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/memories/{memory_id}")
def api_forget_memory(
    memory_id: int,
    space: str = Query(default=memory.DEFAULT_SPACE, min_length=1, max_length=128),
) -> Dict[str, Any]:
    try:
        res = memory.forget(memory_id=memory_id, space=space)
        return {"ok": True, "memory_id": memory_id, "result": res, "request_id": res.get("request_id")}
    except (memory.ContinuumMemoryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("dashboard.app:app", host="127.0.0.1", port=8000, reload=False)
