"""Failed-attempt throttle.

Counters live in process memory, which is fine for a single worker. With
several workers or hosts, keep the counters in Redis instead so they are shared.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, status


class AttemptLimiter:
    def __init__(
        self,
        max_attempts: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _live(self, key: str, now: float) -> deque[float] | None:
        """Drop expired hits for `key`; return what is left, or None."""
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return None
        return hits

    def check(self, key: str) -> None:
        """Raise 429 if `key` has already used up its attempts."""
        now = self._clock()
        with self._lock:
            hits = self._live(key, now)
            if hits is not None and len(hits) >= self.max_attempts:
                retry_after = max(1, int(self.window - (now - hits[0])) + 1)
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many attempts, try again later",
                    headers={"Retry-After": str(retry_after)},
                )

    def record(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            self._live(key, now)
            self._hits[key].append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
