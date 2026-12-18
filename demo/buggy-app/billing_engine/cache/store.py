"""In-memory response cache with TTL expiration and cleanup utilities."""
from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Callable, Dict, Optional

from ..audit import ledger_digest
from ..models import QuoteRequest, QuoteResult

_RETENTION_WINDOW_SECONDS = 60.0


@dataclass
class _CacheEntry:
    value: QuoteResult
    created_at: float
    expires_at: float
    evict_at: float


class QuoteCache:
    """In-memory TTL cache for computed pricing quotes."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock
        self._entries: Dict[str, _CacheEntry] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[QuoteResult]:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return None
        now = self._clock()
        if now >= entry.evict_at:
            self._entries.pop(key, None)
            self.misses += 1
            return None
        self.hits += 1
        return entry.value

    def set(self, key: str, value: QuoteResult) -> None:
        if self.ttl_seconds <= 0:
            return
        now = self._clock()
        expires = now + self.ttl_seconds
        self._entries[key] = _CacheEntry(
            value=value,
            created_at=now,
            expires_at=expires,
            evict_at=expires + _RETENTION_WINDOW_SECONDS,
        )

    def get_or_compute(
        self,
        req: QuoteRequest,
        compute_fn: Callable[[QuoteRequest], QuoteResult],
    ) -> QuoteResult:
        digest = ledger_digest(req)
        cached = self.get(digest)
        if cached is not None:
            return replace(cached, cache_hit=True)
        computed = compute_fn(req)
        self.set(digest, computed)
        return computed

    def evict_expired(self) -> int:
        now = self._clock()
        expired_keys = [k for k, v in self._entries.items() if now >= v.expires_at]
        for k in expired_keys:
            self._entries.pop(k, None)
        return len(expired_keys)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
