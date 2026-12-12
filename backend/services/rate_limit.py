"""App-wide minimum-interval limiter (e.g. Nominatim: max 1 request/second).

Callers are serialised with a lock; each one waits until at least `min_interval_s`
has passed since the previous caller was *actually released* (measured with
time.monotonic after waking, so timer jitter can never shorten the gap).
If the estimated queue wait exceeds `max_wait_s`, RateLimitExceeded is raised
immediately instead of queueing.
Scope: one backend process. Several workers/processes would each have their own limiter.
"""

from __future__ import annotations

import asyncio
import time


class RateLimitExceeded(Exception):
    """The caller would have to wait longer than it is allowed to."""

    def __init__(self, wait_s: float):
        super().__init__(f"local rate limit: would wait {wait_s:.1f} s")
        self.wait_s = wait_s


class MinIntervalLimiter:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._last_release = float("-inf")
        self._waiting = 0
        self._lock: asyncio.Lock | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:  # asyncio.Lock is bound to one loop
            self._lock, self._loop = asyncio.Lock(), loop
        return self._lock

    async def wait_turn(self, min_interval_s: float, max_wait_s: float) -> float:
        """Wait for this caller's turn. Returns the seconds waited."""
        started = time.monotonic()
        remaining = max(0.0, self._last_release + min_interval_s - started)
        estimated = remaining + self._waiting * min_interval_s
        if estimated > max_wait_s:
            raise RateLimitExceeded(estimated)

        lock = self._get_lock()
        self._waiting += 1
        try:
            async with lock:
                while True:
                    delay = self._last_release + min_interval_s - time.monotonic()
                    if delay <= 0:
                        break
                    await asyncio.sleep(delay)
                self._last_release = time.monotonic()
        finally:
            self._waiting -= 1
        return time.monotonic() - started


nominatim_limiter = MinIntervalLimiter()
