"""Tiny in-process TTL cache to reduce external API calls.

Only successful upstream results are cached (errors are never cached).
Per process, not shared between workers; cleared on restart.
"""

from __future__ import annotations

import time
from typing import Any, Awaitable, Callable, Hashable

_MAX_ENTRIES = 512


class TTLCache:
    def __init__(self) -> None:
        self._store: dict[Hashable, tuple[float, Any]] = {}

    def get(self, key: Hashable) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: Hashable, value: Any, ttl_s: float) -> None:
        if len(self._store) >= _MAX_ENTRIES:
            now = time.monotonic()
            for k in [k for k, (exp, _) in self._store.items() if exp <= now]:
                self._store.pop(k, None)
            if len(self._store) >= _MAX_ENTRIES:
                self._store.pop(next(iter(self._store)))
        self._store[key] = (time.monotonic() + ttl_s, value)

    async def get_or_fetch(
        self, key: Hashable, ttl_s: float, fetch: Callable[[], Awaitable[Any]]
    ) -> tuple[Any, bool]:
        """Return (value, from_cache)."""
        cached = self.get(key)
        if cached is not None:
            return cached, True
        value = await fetch()
        self.set(key, value, ttl_s)
        return value, False

    def clear(self) -> None:
        self._store.clear()


cache = TTLCache()
