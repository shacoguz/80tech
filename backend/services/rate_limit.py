"""App-wide minimum-interval limiter (e.g. Nominatim: max 1 request/second).

Each caller reserves the next free time slot, then sleeps until it. Reservation has
no `await` between reading and writing the slot, so it is safe for concurrent
coroutines on one event loop and does not bind to a specific loop.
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
        self._next_slot = 0.0

    async def wait_turn(self, min_interval_s: float, max_wait_s: float) -> float:
        """Wait for a slot at least `min_interval_s` after the previous one. Returns waited seconds."""
        now = time.monotonic()
        slot = max(now, self._next_slot)
        wait = slot - now
        if wait > max_wait_s:
            raise RateLimitExceeded(wait)
        self._next_slot = slot + min_interval_s
        if wait > 0:
            await asyncio.sleep(wait)
        return wait

    def reset(self) -> None:
        self._next_slot = 0.0


nominatim_limiter = MinIntervalLimiter()
