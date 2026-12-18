"""Continuum memory layer — the ONLY module in the project that talks to Geniffy.

All memory operations target an explicit Geniffy space (default: ``team_continuum``)
via ``client.space(space)`` so notes never leak into the API key owner's personal memory.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union

import httpx
from dotenv import load_dotenv
from geniffy import Geniffy, GeniffyError

DEFAULT_SPACE = "team_continuum"
NOTE_TYPES = ("DECISION", "DEAD_END", "WORKING_FIX", "HANDOFF")

logger = logging.getLogger("continuum.memory")

_last_request_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "continuum_last_request_id", default=None
)
_active_agent_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "continuum_active_agent", default=None
)
_recent_request_ids: List[Dict[str, Any]] = []
_MAX_RECENT_IDS = 100

_SECRET_PATTERNS = (
    re.compile("gnf_" + "live_" + r"[A-Za-z0-9_-]{8,}"),
    re.compile("sk-" + r"(?:ant|proj|live|test)-[A-Za-z0-9_-]{12,}"),
    re.compile(r"\b" + "gh" + r"[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b" + "github_" + "pat_" + r"[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\b" + "AI" + "za" + r"[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\b" + "AK" + "IA" + r"[0-9A-Z]{16}\b"),
    re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    re.compile("(?:GENIFFY_API_KEY|CONTINUUM_AGENT_B_KEY)" + r"\s*=\s*\S+"),
)

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "for", "from", "has",
    "have", "in", "into", "is", "it", "not", "of", "on", "or", "that", "the",
    "this", "to", "try", "trying", "use", "using", "was", "with", "would",
    "fix", "bug", "error", "issue", "test", "tests",
})


class ContinuumMemoryError(RuntimeError):
    """Raised when a Geniffy memory call fails, preserving API status and X-Request-ID."""

    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        code: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.request_id = request_id

    def __str__(self) -> str:
        if self.request_id:
            return f"{self.message} [X-Request-ID={self.request_id}]"
        return self.message


def _on_http_response(response: httpx.Response) -> None:
    """Capture and log X-Request-ID on every HTTP response from Geniffy."""
    req_id = response.headers.get("x-request-id") or response.headers.get("X-Request-ID")
    _last_request_id_var.set(req_id)
    if req_id:
        _recent_request_ids.append({
            "method": response.request.method,
            "path": response.request.url.path,
            "status": response.status_code,
            "request_id": req_id,
        })
        if len(_recent_request_ids) > _MAX_RECENT_IDS:
            del _recent_request_ids[: len(_recent_request_ids) - _MAX_RECENT_IDS]
    logger.info(
        "geniffy %s %s -> %s X-Request-ID=%s",
        response.request.method,
        response.request.url.path,
        response.status_code,
        req_id or "-",
    )


def last_request_id() -> Optional[str]:
    """Return the X-Request-ID from the most recent Geniffy response in this context."""
    return _last_request_id_var.get()


def recent_request_ids() -> List[Dict[str, Any]]:
    """Return a copy of recent Geniffy request metadata (method, path, status, request_id)."""
    return list(_recent_request_ids)


def _assert_no_secrets(text: str) -> None:
    for pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise ValueError(
                "Refusing to save note containing potential secret or API key material."
            )


def _validate_space_name(space: str) -> str:
    if not isinstance(space, str) or not space.strip():
        raise ValueError(
            "A non-empty space name is required (e.g. 'team_continuum'); "
            "owner personal memory is never used."
        )
    return space.strip()


def _normalize_note_type(note_type: str) -> str:
    normalized = (note_type or "").strip().upper()
    if normalized not in NOTE_TYPES:
        raise ValueError(
            f"Unsupported note_type {note_type!r}; expected one of {', '.join(NOTE_TYPES)}."
        )
    return normalized


def _sanitize_labels(labels: Optional[Dict[str, Any]]) -> Dict[str, str]:
    clean: Dict[str, str] = {}
    if not labels:
        return clean
    for raw_k, raw_v in labels.items():
        k = str(raw_k).strip()
        v = str(raw_v).strip()
        if not k or not v:
            continue
        clean[k[:64]] = v[:200]
    return clean


def _wrap_geniffy_error(operation: str, exc: GeniffyError) -> ContinuumMemoryError:
    req_id = exc.request_id or last_request_id()
    logger.error(
        "geniffy %s failed: %s (status=%s code=%s X-Request-ID=%s)",
        operation,
        exc.message,
        exc.status,
        exc.code,
        req_id or "-",
    )
    return ContinuumMemoryError(
        f"{operation} failed: {exc.message}",
        status=exc.status,
        code=exc.code,
        request_id=req_id,
    )


@contextlib.contextmanager
def agent_context(agent: Optional[str]) -> Iterator[None]:
    """Bind the calling agent identity (e.g. 'opencode') for scoped key selection."""
    token = _active_agent_var.set((agent or "").strip() or None)
    try:
        yield
    finally:
        _active_agent_var.reset(token)


def resolve_api_key(*, api_key: Optional[str] = None, agent: Optional[str] = None) -> Optional[str]:
    """Resolve the Geniffy API key without printing or leaking credentials.

    Agent B (e.g. 'opencode', 'agent_b', or CONTINUUM_USE_AGENT_B_KEY=1) uses
    CONTINUUM_AGENT_B_KEY when set, never falling back to the owner .env key when
    CONTINUUM_AGENT_B_KEY is supplied explicitly in the environment.
    """
    if api_key is not None and api_key.strip():
        return api_key.strip()

    effective_agent = (agent or _active_agent_var.get() or os.environ.get("CONTINUUM_AGENT", "")).strip().lower()
    prefer_agent_b = (
        effective_agent in ("opencode", "agent_b", "agent-b")
        or os.environ.get("CONTINUUM_USE_AGENT_B_KEY", "").strip() == "1"
    )
    agent_b_key = os.environ.get("CONTINUUM_AGENT_B_KEY", "").strip()
    owner_env_key = os.environ.get("GENIFFY_API_KEY", "").strip()

    if agent_b_key and (prefer_agent_b or not owner_env_key):
        return agent_b_key
    if owner_env_key:
        return owner_env_key
    if os.environ.get("CONTINUUM_REQUIRE_AGENT_B_KEY", "").strip() == "1":
        return None

    repo_dotenv = Path(__file__).resolve().parent / ".env"
    if repo_dotenv.is_file():
        load_dotenv(repo_dotenv, override=False)
    loaded = os.environ.get("GENIFFY_API_KEY", "").strip()
    return loaded or None


def _build_client(
    *,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout: float = 60.0,
    agent: Optional[str] = None,
) -> Geniffy:
    resolved_key = resolve_api_key(api_key=api_key, agent=agent)
    http_client = httpx.Client(
        timeout=timeout,
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=60.0),
        event_hooks={"response": [_on_http_response]},
    )
    try:
        return Geniffy(
            api_key=resolved_key,
            base_url=base_url,
            timeout=timeout,
            http_client=http_client,
            integration="continuum/0.1.0",
        )
    except GeniffyError as exc:
        http_client.close()
        raise _wrap_geniffy_error("client_init", exc) from exc
    except Exception:
        http_client.close()
        raise


def space_for(
    space: str = DEFAULT_SPACE,
    *,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout: float = 60.0,
    agent: Optional[str] = None,
) -> Geniffy:
    """Return a Geniffy client bound exclusively to ``space`` (never personal memory)."""
    target = _validate_space_name(space)
    root = _build_client(api_key=api_key, base_url=base_url, timeout=timeout, agent=agent)
    try:
        return root.space(target)
    except GeniffyError as exc:
        root.close()
        raise _wrap_geniffy_error(f"space_for({target})", exc) from exc


def _format_note(note_type: str, text: str) -> str:
    clean = text.strip()
    if note_type == "DEAD_END":
        return f"[DEAD_END] Failed approach (do not retry): {clean}"
    if note_type == "WORKING_FIX":
        return f"[WORKING_FIX] Verified working fix: {clean}"
    if note_type == "DECISION":
        return f"[DECISION] Engineering decision: {clean}"
    return f"[HANDOFF] {clean}"


def _source_to_dict(src: Any, *, space: str) -> Dict[str, Any]:
    return {
        "source_id": src.id,
        "kind": src.kind,
        "title": src.title,
        "status": src.status,
        "facts": src.facts,
        "error": src.error,
        "external_id": src.external_id,
        "labels": dict(src.labels or {}),
        "added_at": src.added_at,
        "space": space,
        "request_id": last_request_id(),
    }


def _memory_to_dict(mem_obj: Any) -> Dict[str, Any]:
    if isinstance(mem_obj, dict):
        src = mem_obj.get("source") or {}
        labels = dict(src.get("labels") or {}) if isinstance(src, dict) else {}
        return {
            "id": int(mem_obj["id"]),
            "text": str(mem_obj.get("text") or ""),
            "kind": str(mem_obj.get("kind") or "detail"),
            "status": str(mem_obj.get("status") or "current"),
            "learned_at": mem_obj.get("learned_at"),
            "said_at": mem_obj.get("said_at"),
            "date": mem_obj.get("date"),
            "quote": mem_obj.get("quote"),
            "source": {
                "id": src.get("id") if isinstance(src, dict) else None,
                "kind": src.get("kind") if isinstance(src, dict) else "other",
                "title": src.get("title") if isinstance(src, dict) else "",
                "labels": labels,
            },
            "type": labels.get("type") or _infer_note_type(str(mem_obj.get("text") or ""), src),
        }

    src_ref = getattr(mem_obj, "source", None)
    labels = dict(src_ref.labels or {}) if src_ref else {}
    return {
        "id": int(mem_obj.id),
        "text": str(mem_obj.text),
        "kind": str(mem_obj.kind),
        "status": str(mem_obj.status),
        "learned_at": mem_obj.learned_at,
        "said_at": mem_obj.said_at,
        "date": mem_obj.date,
        "quote": getattr(mem_obj, "quote", None),
        "source": {
            "id": src_ref.id if src_ref else None,
            "kind": src_ref.kind if src_ref else "other",
            "title": src_ref.title if src_ref else "",
            "labels": labels,
        },
        "type": labels.get("type") or _infer_note_type(str(mem_obj.text), src_ref),
    }


def _infer_note_type(text: str, source: Any = None) -> str:
    upper = text.upper()
    for t in NOTE_TYPES:
        if f"[{t}]" in upper or t in upper[:32]:
            return t
    title = ""
    if isinstance(source, dict):
        title = str(source.get("title") or "")
    elif source is not None:
        title = str(getattr(source, "title", "") or "")
    upper_title = title.upper()
    for t in NOTE_TYPES:
        if t in upper_title:
            return t
    return "OTHER"


def recall(
    cue: str = "",
    *,
    project: Optional[str] = None,
    budget_chars: int = 6000,
    space: str = DEFAULT_SPACE,
    full: bool = False,
    api_key: Optional[str] = None,
) -> Union[str, Dict[str, Any]]:
    """Retrieve the Geniffy session briefing for ``space``."""
    mem = space_for(space, api_key=api_key)
    try:
        data = mem.briefing_full(project=project, cue=cue, budget_chars=budget_chars)
        if full:
            result = dict(data)
            result["space"] = _validate_space_name(space)
            result["request_id"] = last_request_id()
            return result
        return str(data.get("briefing") or "")
    except GeniffyError as exc:
        raise _wrap_geniffy_error("recall", exc) from exc
    finally:
        mem.close()


def _strip_note_prefix(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^\[(?:DEAD_END|WORKING_FIX|DECISION|HANDOFF)\]\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"^(?:Failed approach \(do not retry\):|Verified working fix:|Engineering decision:)\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _note_dedup_key(note_type: str, text: str) -> str:
    norm = _strip_note_prefix(text).rstrip(".;:")
    digest = hashlib.sha256(f"{note_type}:{norm}".encode("utf-8")).hexdigest()[:24]
    return f"continuum-{note_type.lower()}-{digest}"


def _texts_are_duplicate(cand_text: str, existing_text: str) -> bool:
    a_norm = _strip_note_prefix(cand_text).rstrip(".;:")
    b_norm = _strip_note_prefix(existing_text).rstrip(".;:")
    if not a_norm or not b_norm:
        return False
    if a_norm == b_norm:
        return True
    shorter, longer = (a_norm, b_norm) if len(a_norm) <= len(b_norm) else (b_norm, a_norm)
    if len(shorter) >= 24 and shorter in longer:
        return True
    tok_a = _significant_tokens(a_norm)
    tok_b = _significant_tokens(b_norm)
    if len(tok_a) >= 4 and len(tok_b) >= 4:
        jaccard = len(tok_a & tok_b) / len(tok_a | tok_b)
        if jaccard >= 0.85:
            return True
    return False


def remember(
    note_type: str,
    text: str,
    *,
    title: Optional[str] = None,
    project: Optional[str] = None,
    external_id: Optional[str] = None,
    labels: Optional[Dict[str, str]] = None,
    wait: bool = False,
    wait_timeout: float = 60.0,
    space: str = DEFAULT_SPACE,
    deduplicate: bool = True,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Store a typed note (DECISION / DEAD_END / WORKING_FIX / HANDOFF) in ``space``.

    Deduplicates DEAD_END / WORKING_FIX / DECISION / HANDOFF notes so identical or
    near-identical notes are never stored twice in the same space.
    """
    normalized_type = _normalize_note_type(note_type)
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("Note text cannot be empty.")
    _assert_no_secrets(clean_text)

    dedup_key = _note_dedup_key(normalized_type, clean_text)
    merged_labels = _sanitize_labels(labels)
    merged_labels["type"] = normalized_type
    merged_labels["dedup_key"] = dedup_key
    if project and project.strip():
        merged_labels["project"] = project.strip()[:200]

    note_title = (title or f"{normalized_type}: {clean_text[:72]}").strip()[:300]
    formatted = _format_note(normalized_type, clean_text)
    effective_external_id = external_id or dedup_key

    target_space = _validate_space_name(space)
    mem = space_for(target_space, api_key=api_key)
    try:
        if deduplicate and normalized_type in ("DEAD_END", "WORKING_FIX", "DECISION", "HANDOFF"):
            type_filter: Dict[str, Union[str, List[str]]] = {"type": normalized_type}
            existing_sources = list(mem.sources.list(limit=100, labels=type_filter).sources)
            for esrc in existing_sources:
                esrc_labels = dict(getattr(esrc, "labels", None) or {})
                if (
                    getattr(esrc, "external_id", None) == effective_external_id
                    or esrc_labels.get("dedup_key") == dedup_key
                    or _texts_are_duplicate(clean_text, str(getattr(esrc, "title", "") or ""))
                ):
                    return {
                        **_source_to_dict(esrc, space=target_space),
                        "note_type": normalized_type,
                        "deduplicated": True,
                    }

            existing_memories = list(mem.memories.list(limit=100, labels=type_filter).memories)
            src_by_id = {getattr(s, "id", None): s for s in existing_sources}
            for emem in existing_memories:
                emem_dict = _memory_to_dict(emem)
                if _texts_are_duplicate(clean_text, emem_dict["text"]):
                    src_id = (emem_dict.get("source") or {}).get("id")
                    matched_src = src_by_id.get(src_id)
                    base_dict = (
                        _source_to_dict(matched_src, space=target_space)
                        if matched_src is not None
                        else {
                            "source_id": src_id,
                            "kind": "note",
                            "title": note_title,
                            "status": "learned",
                            "facts": None,
                            "error": None,
                            "external_id": effective_external_id,
                            "labels": merged_labels,
                            "added_at": emem_dict.get("learned_at"),
                            "space": target_space,
                            "request_id": last_request_id(),
                        }
                    )
                    return {
                        **base_dict,
                        "note_type": normalized_type,
                        "deduplicated": True,
                        "existing_memory_id": emem_dict["id"],
                    }

        src = mem.memories.add(
            formatted,
            title=note_title,
            external_id=effective_external_id,
            labels=merged_labels,
        )
        if wait:
            src = mem.sources.wait(src.id, timeout=wait_timeout)
        return {
            **_source_to_dict(src, space=target_space),
            "note_type": normalized_type,
            "deduplicated": False,
        }
    except GeniffyError as exc:
        raise _wrap_geniffy_error(f"remember({normalized_type})", exc) from exc
    finally:
        mem.close()


def wait_for_source(
    source_id: str,
    *,
    timeout: float = 60.0,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Wait until Geniffy finishes learning from ``source_id``."""
    target_space = _validate_space_name(space)
    mem = space_for(target_space)
    try:
        src = mem.sources.wait(source_id, timeout=timeout)
        return _source_to_dict(src, space=target_space)
    except GeniffyError as exc:
        raise _wrap_geniffy_error(f"wait_for_source({source_id})", exc) from exc
    finally:
        mem.close()


def _significant_tokens(text: str) -> set[str]:
    tokens = {tok for tok in re.findall(r"[a-z0-9_]+", text.lower()) if len(tok) >= 3}
    return tokens - _STOPWORDS


def _is_dead_end_record(item: Dict[str, Any]) -> bool:
    src = item.get("source") or {}
    labels = src.get("labels") or {}
    if labels.get("type") == "DEAD_END":
        return True
    text = str(item.get("text") or "")
    title = str(src.get("title") or "")
    return "[DEAD_END]" in text.upper() or "DEAD_END" in title.upper()


def search_dead_ends(
    query: str,
    *,
    limit: int = 10,
    project: Optional[str] = None,
    space: str = DEFAULT_SPACE,
) -> List[Dict[str, Any]]:
    """Search recorded DEAD_END notes for approaches matching ``query``.

    Returns an empty list when no recorded dead end actually matches the proposed fix.
    """
    clean_query = (query or "").strip()
    if not clean_query:
        raise ValueError("Search query cannot be empty.")

    dead_end_labels: Dict[str, Union[str, List[str]]] = {"type": "DEAD_END"}
    if project and project.strip():
        dead_end_labels["project"] = project.strip()

    mem = space_for(space)
    try:
        # Fast short-circuit: check whether any DEAD_END sources or memories exist in this space.
        existing_sources = mem.sources.list(limit=10, labels=dead_end_labels)
        existing_memories = mem.memories.list(limit=10, labels=dead_end_labels)
        if existing_sources.total == 0 and existing_memories.total == 0:
            return []

        matches: List[Dict[str, Any]] = []
        seen_keys: set[str] = set()

        def _add_match(entry: Dict[str, Any]) -> None:
            key = f"mem:{entry['id']}" if entry.get("id") is not None else f"src:{entry.get('source', {}).get('id')}:{entry.get('text', '')[:60]}"
            if key not in seen_keys:
                seen_keys.add(key)
                matches.append(entry)

        # 1) Use Geniffy's grounded judgment (ask) on DEAD_END-labelled notes so unrelated fixes
        #    are never falsely flagged just because search() always returns top-k results.
        question = (
            f"An engineer is about to try this fix: {clean_query!r}. "
            "Does any recorded DEAD_END describe this same fix or approach as having already failed? "
            "Start your answer with YES if a recorded DEAD_END tried this same fix/mechanism and failed, "
            "or start with NO if the recorded DEAD_ENDs describe different approaches."
        )
        ans = mem.ask(question, labels=dead_end_labels)
        answer_text = (ans.answer or "").strip()
        upper_answer = answer_text.upper()

        if ans.answer is not None:
            if upper_answer.startswith("YES"):
                for m in ans.memories[:limit]:
                    d = _memory_to_dict(m)
                    d["match_reason"] = answer_text
                    d["request_id"] = last_request_id()
                    _add_match(d)
                if matches:
                    return matches[:limit]
            elif upper_answer.startswith("NO"):
                return []

        # 2) If ask() did not return a clear YES/NO (for example, source was just added and is still
        #    reading, or ask() returned None), inspect context_full and unlearned saved passages.
        if not upper_answer.startswith("NO"):
            ctx = mem.context_full(
                f"Is trying '{clean_query}' a known dead end that already failed?",
                limit=limit,
                labels=dead_end_labels,
            )
            if not ctx.get("empty"):
                query_tokens = _significant_tokens(clean_query)
                for raw_m in ctx.get("memories") or []:
                    d = _memory_to_dict(raw_m)
                    cand_tokens = _significant_tokens(d["text"] + " " + d["source"].get("title", ""))
                    if not query_tokens or len(query_tokens & cand_tokens) >= 1:
                        d["match_reason"] = ctx.get("context", "")
                        d["request_id"] = last_request_id()
                        _add_match(d)

        # 3) Check strictly unlearned (`reading`) `saved` passages in search_full when ask() had no answer.
        if not matches and ans.answer is None:
            full_search = mem.search_full(clean_query, limit=max(limit, 10))
            query_tokens = _significant_tokens(clean_query)
            for saved in full_search.get("saved") or []:
                if saved.get("status") == "learned" or not _is_dead_end_record(saved):
                    continue
                saved_text = str(saved.get("text") or "")
                saved_tokens = _significant_tokens(saved_text)
                overlap = query_tokens & saved_tokens
                if len(overlap) >= min(2, len(query_tokens)):
                    src = saved.get("source") or {}
                    _add_match({
                        "id": None,
                        "text": saved_text,
                        "kind": "detail",
                        "status": str(saved.get("status") or "reading"),
                        "source": {
                            "id": src.get("id"),
                            "kind": src.get("kind", "note"),
                            "title": src.get("title", ""),
                            "labels": dict(src.get("labels") or {}),
                        },
                        "type": "DEAD_END",
                        "match_reason": f"Matched freshly saved DEAD_END (overlap: {', '.join(sorted(overlap))})",
                        "request_id": last_request_id(),
                    })

        return matches[:limit]
    except GeniffyError as exc:
        raise _wrap_geniffy_error("search_dead_ends", exc) from exc
    finally:
        mem.close()


def handoff(
    done: str,
    next: str = "",
    broken: str = "",
    *,
    project: Optional[str] = None,
    wait: bool = False,
    wait_timeout: float = 60.0,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Save a structured HANDOFF note recording what is done, what is next, and what is broken."""
    done_clean = (done or "").strip()
    next_clean = (next or "").strip()
    broken_clean = (broken or "").strip()
    if not any([done_clean, next_clean, broken_clean]):
        raise ValueError("At least one of done, next, or broken must be non-empty.")

    parts = [
        f"Done: {done_clean or 'none'}",
        f"Next: {next_clean or 'none'}",
        f"Broken / Open issues: {broken_clean or 'none'}",
    ]
    body = " | ".join(parts)
    return remember(
        "HANDOFF",
        body,
        title="HANDOFF: Session summary",
        project=project,
        wait=wait,
        wait_timeout=wait_timeout,
        space=space,
    )


def correct_memory(
    memory_id: int,
    text: str,
    *,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Mark an existing memory wrong and replace it with the corrected text."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("Correction text cannot be empty.")
    _assert_no_secrets(clean_text)

    mem = space_for(space)
    try:
        res = dict(mem.memories.correct(int(memory_id), clean_text))
        res["request_id"] = last_request_id()
        return res
    except GeniffyError as exc:
        raise _wrap_geniffy_error(f"correct_memory({memory_id})", exc) from exc
    finally:
        mem.close()


def context(
    question: str,
    *,
    limit: int = 12,
    kind: Optional[str] = None,
    labels: Optional[Dict[str, Union[str, List[str]]]] = None,
    with_sources: bool = True,
    full: bool = False,
    space: str = DEFAULT_SPACE,
) -> Union[str, Dict[str, Any]]:
    """Retrieve grounded context from Geniffy for ``question`` in ``space``."""
    clean_q = (question or "").strip()
    if not clean_q:
        raise ValueError("Context question cannot be empty.")

    mem = space_for(space)
    try:
        if full:
            res = dict(
                mem.context_full(
                    clean_q,
                    limit=limit,
                    kind=kind,  # type: ignore[arg-type]
                    with_sources=with_sources,
                    labels=labels,
                )
            )
            res["memories"] = [_memory_to_dict(m) for m in res.get("memories") or []]
            res["request_id"] = last_request_id()
            return res
        return str(
            mem.context(
                clean_q,
                limit=limit,
                kind=kind,  # type: ignore[arg-type]
                with_sources=with_sources,
                labels=labels,
            )
        )
    except GeniffyError as exc:
        raise _wrap_geniffy_error("context", exc) from exc
    finally:
        mem.close()


def forget(
    *,
    memory_id: Optional[int] = None,
    source_id: Optional[str] = None,
    external_id: Optional[str] = None,
    space_name: Optional[str] = None,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Forget a single memory, a source (by id or external_id), or an entire space."""
    provided = sum(
        x is not None for x in (memory_id, source_id, external_id, space_name)
    )
    if provided != 1:
        raise ValueError(
            "Pass exactly one of memory_id, source_id, external_id, or space_name."
        )

    if space_name is not None:
        target = _validate_space_name(space_name)
        mem = space_for(target)
        try:
            res = dict(mem.forget_space(target))
            res["space"] = target
            res["request_id"] = last_request_id()
            return res
        except GeniffyError as exc:
            raise _wrap_geniffy_error(f"forget(space={target})", exc) from exc
        finally:
            mem.close()

    mem = space_for(space)
    try:
        if memory_id is not None:
            mem.memories.delete(int(memory_id))
            return {"deleted": "memory", "id": int(memory_id), "request_id": last_request_id()}
        if source_id is not None:
            mem.sources.delete(source_id)
            return {"deleted": "source", "id": source_id, "request_id": last_request_id()}
        assert external_id is not None
        mem.sources.delete(external_id=external_id)
        return {"deleted": "source", "external_id": external_id, "request_id": last_request_id()}
    except GeniffyError as exc:
        raise _wrap_geniffy_error("forget", exc) from exc
    finally:
        mem.close()


def forget_space(space_name: str) -> Dict[str, Any]:
    """Erase all memories, sources, and files stored in ``space_name``."""
    return forget(space_name=space_name)


def list_memories(
    *,
    kind: Optional[str] = None,
    limit: int = 100,
    labels: Optional[Dict[str, Union[str, List[str]]]] = None,
    space: str = DEFAULT_SPACE,
) -> List[Dict[str, Any]]:
    """List stored memories in ``space`` as plain dictionaries."""
    mem = space_for(space)
    try:
        items: List[Dict[str, Any]] = []
        for idx, m in enumerate(
            mem.memories.iter(kind=kind, page_size=min(limit, 100), labels=labels)  # type: ignore[arg-type]
        ):
            items.append(_memory_to_dict(m))
            if idx + 1 >= limit:
                break
        return items
    except GeniffyError as exc:
        raise _wrap_geniffy_error("list_memories", exc) from exc
    finally:
        mem.close()


def list_sources(
    *,
    limit: int = 100,
    labels: Optional[Dict[str, Union[str, List[str]]]] = None,
    space: str = DEFAULT_SPACE,
) -> List[Dict[str, Any]]:
    """List sources saved in ``space``."""
    target_space = _validate_space_name(space)
    mem = space_for(target_space)
    try:
        page = mem.sources.list(limit=min(limit, 100), labels=labels)
        return [_source_to_dict(s, space=target_space) for s in page.sources]
    except GeniffyError as exc:
        raise _wrap_geniffy_error("list_sources", exc) from exc
    finally:
        mem.close()


def create_scoped_key(
    name: str,
    *,
    expires_at: str = "2027-01-31",
    rpm: Optional[int] = None,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Create a Geniffy API key scoped strictly to ``space`` (used by scripts/setup_team.py)."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Key name cannot be empty.")
    target_space = _validate_space_name(space)
    mem = space_for(target_space)
    try:
        key_obj = mem.keys.create(name=clean_name, rpm=rpm, expires_at=expires_at)
        return {
            "id": key_obj.id,
            "name": key_obj.name,
            "space": key_obj.space,
            "key": key_obj.key,
            "starts_with": key_obj.starts_with,
            "created_at": key_obj.created_at,
            "expires_at": key_obj.expires_at,
            "request_id": last_request_id(),
        }
    except GeniffyError as exc:
        raise _wrap_geniffy_error(f"create_scoped_key({clean_name})", exc) from exc
    finally:
        mem.close()


def revoke_scoped_key(key_id: int, *, space: str = DEFAULT_SPACE) -> Dict[str, Any]:
    """Revoke a Geniffy API key by id."""
    target_space = _validate_space_name(space)
    mem = space_for(target_space)
    try:
        mem.keys.revoke(int(key_id))
        return {"revoked": True, "id": int(key_id), "request_id": last_request_id()}
    except GeniffyError as exc:
        raise _wrap_geniffy_error(f"revoke_scoped_key({key_id})", exc) from exc
    finally:
        mem.close()


def verify_scoped_key_scope(
    scoped_api_key: str,
    *,
    allowed_space: str = DEFAULT_SPACE,
    disallowed_space: str = "test_unauthorized_scope_check",
) -> Dict[str, Any]:
    """Verify a scoped key can access ``allowed_space`` and is rejected on ``disallowed_space``."""
    clean_key = (scoped_api_key or "").strip()
    if not clean_key:
        raise ValueError("Scoped API key cannot be empty.")
    allowed_target = _validate_space_name(allowed_space)
    disallowed_target = _validate_space_name(disallowed_space)
    if allowed_target == disallowed_target:
        raise ValueError("allowed_space and disallowed_space must differ.")

    allowed_ok = False
    allowed_req_id: Optional[str] = None
    mem_allowed = space_for(allowed_target, api_key=clean_key)
    try:
        mem_allowed.briefing_full(cue="scope verification", budget_chars=500)
        allowed_ok = True
        allowed_req_id = last_request_id()
    finally:
        mem_allowed.close()

    rejected = False
    rejected_status: Optional[int] = None
    rejected_code: Optional[str] = None
    rejected_req_id: Optional[str] = None
    mem_blocked = space_for(disallowed_target, api_key=clean_key)
    try:
        try:
            mem_blocked.memories.list(limit=1)
        except GeniffyError as exc:
            rejected = True
            rejected_status = exc.status
            rejected_code = exc.code
            rejected_req_id = exc.request_id or last_request_id()
    finally:
        mem_blocked.close()

    return {
        "allowed_space": allowed_target,
        "allowed_ok": allowed_ok,
        "allowed_request_id": allowed_req_id,
        "disallowed_space": disallowed_target,
        "rejected": rejected,
        "rejected_status": rejected_status,
        "rejected_code": rejected_code,
        "rejected_request_id": rejected_req_id,
    }


def ask(
    question: str,
    *,
    labels: Optional[Dict[str, Union[str, List[str]]]] = None,
    space: str = DEFAULT_SPACE,
) -> Dict[str, Any]:
    """Ask a grounded question against ``space``."""
    clean_q = (question or "").strip()
    if not clean_q:
        raise ValueError("Question cannot be empty.")
    mem = space_for(space)
    try:
        ans = mem.ask(clean_q, labels=labels)
        return {
            "question": ans.question,
            "answer": ans.answer,
            "message": ans.message,
            "why": ans.why,
            "clash": ans.clash,
            "memories": [_memory_to_dict(m) for m in ans.memories],
            "request_id": last_request_id(),
        }
    except GeniffyError as exc:
        raise _wrap_geniffy_error("ask", exc) from exc
    finally:
        mem.close()


def find_stale_decisions(
    *,
    project: Optional[str] = None,
    space: str = DEFAULT_SPACE,
) -> List[Dict[str, Any]]:
    """Detect older DECISION notes that clash with or are superseded by newer ones."""
    labels: Dict[str, Union[str, List[str]]] = {"type": "DECISION"}
    if project and project.strip():
        labels["project"] = project.strip()

    mem = space_for(space)
    try:
        page = mem.memories.list(limit=100, labels=labels)
        decisions = [_memory_to_dict(m) for m in page.memories]

        decisions.sort(key=lambda d: (str(d.get("learned_at") or d.get("said_at") or ""), d["id"]))
        by_id = {d["id"]: d for d in decisions}
        by_source_id = {
            str(d["source"]["id"]): d
            for d in decisions
            if isinstance(d.get("source"), dict) and d["source"].get("id")
        }
        newest = decisions[-1] if decisions else None
        flagged: List[Dict[str, Any]] = []
        seen_ids: set[int] = set()

        # 1) Geniffy native clash / superseded status detection: flag older non-current decisions.
        for d in decisions:
            if d.get("status") not in ("current", ""):
                # Do not flag the newest decision itself if both share status='clash'.
                if newest is not None and d["id"] == newest["id"] and len(decisions) >= 2:
                    continue
                seen_ids.add(d["id"])
                flagged.append({
                    "old_id": d["id"],
                    "old_text": d["text"],
                    "learned_at": d.get("learned_at"),
                    "status": d.get("status"),
                    "newer_id": newest["id"] if (newest is not None and newest["id"] != d["id"]) else None,
                    "newer_text": newest["text"] if (newest is not None and newest["id"] != d["id"]) else None,
                    "reason": f"Geniffy marked memory status={d.get('status')!r} against newer decision #{newest['id']}.",
                    "request_id": last_request_id(),
                })

        # 2) Semantic check across >= 2 DECISION memories via Geniffy ask().
        if len(decisions) >= 2 and newest is not None and not flagged:
            numbered = "\n".join(
                f"- id={d['id']} ({d.get('learned_at') or d.get('date') or 'unknown date'}): {d['text']}"
                for d in decisions
            )
            q = (
                "Review these recorded DECISION notes in chronological order:\n"
                f"{numbered}\n\n"
                "Do any older DECISION notes conflict with, contradict, or get superseded by a newer DECISION note? "
                "Start with YES or NO. If YES, include lines formatted as "
                "CONFLICT old_id=<id> new_id=<id> reason=<brief reason>."
            )
            ans = mem.ask(q, labels=labels)
            answer_text = (ans.answer or "").strip()
            upper_ans = answer_text.upper()
            if answer_text and not upper_ans.startswith("NO") and upper_ans != "NONE":
                for line in answer_text.splitlines():
                    m_pair = re.search(
                        r"old_id\s*=\s*(\d+).*?new_id\s*=\s*(\d+)(?:.*?reason\s*=\s*(.+))?",
                        line,
                        re.IGNORECASE,
                    )
                    if m_pair:
                        old_id = int(m_pair.group(1))
                        new_id = int(m_pair.group(2))
                        reason = (m_pair.group(3) or answer_text).strip()
                        if old_id in by_id and old_id not in seen_ids:
                            seen_ids.add(old_id)
                            newer = by_id.get(new_id)
                            flagged.append({
                                "old_id": old_id,
                                "old_text": by_id[old_id]["text"],
                                "learned_at": by_id[old_id].get("learned_at"),
                                "status": by_id[old_id].get("status"),
                                "newer_id": new_id if newer else None,
                                "newer_text": newer["text"] if newer else None,
                                "reason": reason,
                                "request_id": last_request_id(),
                            })

                # Fallback when Geniffy answers YES / flags clash in prose without exact old_id/new_id tokens.
                if not flagged and (upper_ans.startswith("YES") or ans.clash):
                    candidates = [
                        _memory_to_dict(m) for m in (ans.memories or []) if getattr(m, "id", None) in by_id
                    ]
                    if len(candidates) >= 2:
                        candidates.sort(key=lambda d: (str(d.get("learned_at") or d.get("said_at") or ""), d["id"]))
                        old_cand, new_cand = candidates[0], candidates[-1]
                    else:
                        old_cand, new_cand = decisions[0], newest
                    if old_cand["id"] != new_cand["id"]:
                        flagged.append({
                            "old_id": old_cand["id"],
                            "old_text": old_cand["text"],
                            "learned_at": old_cand.get("learned_at"),
                            "status": old_cand.get("status"),
                            "newer_id": new_cand["id"],
                            "newer_text": new_cand["text"],
                            "reason": answer_text,
                            "request_id": last_request_id(),
                        })

        # 3) Source-level check: Geniffy often consolidates opposing DECISION facts into one active memory,
        # so inspect chronological raw DECISION sources when fewer than 2 active memories conflicted above.
        if not flagged:
            sources_page = mem.sources.list(limit=100, labels=labels)
            raw_sources = list(getattr(sources_page, "sources", None) or [])
            if len(raw_sources) >= 2:
                raw_sources.sort(
                    key=lambda s: (str(getattr(s, "added_at", "") or ""), str(getattr(s, "id", "") or ""))
                )
                source_entries: List[Dict[str, Any]] = []
                for idx, src in enumerate(raw_sources):
                    sid = str(getattr(src, "id", ""))
                    src_text = ""
                    try:
                        src_text = str(mem.sources.text(sid) or "").strip()
                    except GeniffyError:
                        src_text = ""
                    if not src_text:
                        src_text = str(getattr(src, "title", "") or "").strip()
                    linked_mem = by_source_id.get(sid)
                    source_entries.append({
                        "idx": idx,
                        "source_id": sid,
                        "added_at": getattr(src, "added_at", None),
                        "text": _strip_note_prefix(src_text) or src_text,
                        "raw_text": src_text,
                        "memory_id": linked_mem["id"] if linked_mem else None,
                    })

                numbered_sources = "\n".join(
                    f"- idx={e['idx']} source_id={e['source_id']} ({e['added_at'] or 'unknown time'}): {e['text']}"
                    for e in source_entries
                    if e["text"]
                )
                if sum(1 for e in source_entries if e["text"]) >= 2:
                    q_src = (
                        "Compare these recorded DECISION sources strictly against each other in chronological order "
                        "(do not rely on external memory, only compare the exact text lines below):\n"
                        f"{numbered_sources}\n\n"
                        "Does any earlier idx (smaller idx) conflict with, contradict, or get superseded by a newer idx (larger idx)? "
                        "Start your answer with YES or NO. If YES, add lines formatted as "
                        "CONFLICT old_idx=<int> new_idx=<int> reason=<brief reason>."
                    )
                    ans_src = mem.ask(q_src, labels=labels)
                    src_answer = (ans_src.answer or "").strip()
                    upper_src = src_answer.upper()
                    if src_answer and not upper_src.startswith("NO") and upper_src != "NONE":
                        seen_src_idx: set[int] = set()
                        for line in src_answer.splitlines():
                            m_idx = re.search(
                                r"old_idx\s*=\s*(\d+).*?new_idx\s*=\s*(\d+)(?:.*?reason\s*=\s*(.+))?",
                                line,
                                re.IGNORECASE,
                            )
                            if m_idx:
                                old_i = int(m_idx.group(1))
                                new_i = int(m_idx.group(2))
                                if (
                                    0 <= old_i < new_i < len(source_entries)
                                    and old_i not in seen_src_idx
                                ):
                                    seen_src_idx.add(old_i)
                                    old_e = source_entries[old_i]
                                    new_e = source_entries[new_i]
                                    flagged.append({
                                        "old_id": old_e["memory_id"],
                                        "old_source_id": old_e["source_id"],
                                        "old_text": old_e["text"],
                                        "learned_at": old_e["added_at"],
                                        "status": "superseded" if old_e["memory_id"] is None else "stale",
                                        "newer_id": new_e["memory_id"] or (newest["id"] if newest else None),
                                        "newer_source_id": new_e["source_id"],
                                        "newer_text": new_e["text"],
                                        "reason": (m_idx.group(3) or src_answer).strip(),
                                        "request_id": last_request_id(),
                                    })
                        if not flagged and (upper_src.startswith("YES") or ans_src.clash):
                            old_e = source_entries[0]
                            new_e = source_entries[-1]
                            if old_e["source_id"] != new_e["source_id"]:
                                flagged.append({
                                    "old_id": old_e["memory_id"],
                                    "old_source_id": old_e["source_id"],
                                    "old_text": old_e["text"],
                                    "learned_at": old_e["added_at"],
                                    "status": "superseded" if old_e["memory_id"] is None else "stale",
                                    "newer_id": new_e["memory_id"] or (newest["id"] if newest else None),
                                    "newer_source_id": new_e["source_id"],
                                    "newer_text": new_e["text"],
                                    "reason": src_answer,
                                    "request_id": last_request_id(),
                                })

        return flagged
    except GeniffyError as exc:
        raise _wrap_geniffy_error("find_stale_decisions", exc) from exc
    finally:
        mem.close()
