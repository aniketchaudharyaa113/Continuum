"""In-memory TTL cache for computed billing quotes."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

from .models import QuoteRequest, QuoteResult
from .normalizer import build_cache_key


@dataclass
class _CacheEntry:
    value: QuoteResult
    expires_at: float


class QuoteCache:
    """Stores computed QuoteResult objects keyed by canonical request keys."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock
        self._entries: Dict[str, _CacheEntry] = {}

    def get(self, key: str) -> Optional[QuoteResult]:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if self._clock() >= entry.expires_at:
            self._entries.pop(key, None)
            return None
        return entry.value

    def lookup(self, req: QuoteRequest) -> Optional[QuoteResult]:
        return self.get(build_cache_key(req))

    def set(self, key: str, value: QuoteResult) -> None:
        if self.ttl_seconds <= 0:
            return
        self._entries[key] = _CacheEntry(
            value=value,
            expires_at=self._clock() + self.ttl_seconds,
        )

    def store(self, req: QuoteRequest, value: QuoteResult) -> None:
        self.set(build_cache_key(req), value)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
