"""In-memory sliding-window rate limiter.

Two limits protect the AI tutor:
- per client: one student cannot use up the shared quota;
- global: stay under the LLM provider's free limit (SEA-LION: 10 requests/minute for the
  whole app), so students get a clear "busy" message instead of a provider error.

In memory only, so limits reset on restart and are per server process. That is enough for
one free-tier instance; a shared store (e.g. Redis) would be needed for several instances.
"""

import time
from collections import deque
from collections.abc import Callable

from starlette.requests import HTTPConnection


def client_key(connection: HTTPConnection) -> str:
    """Rate-limit key for a request or WebSocket: the client's IP address.

    Behind a proxy (Render, Phase 9) run uvicorn with --proxy-headers so this is the
    student's address rather than the proxy's.
    """
    return connection.client.host if connection.client else "unknown"


class SlidingWindowLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    @property
    def enabled(self) -> bool:
        return self.limit > 0

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits.get(key)
        if hits is None:
            return deque()
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
        return hits

    def retry_after(self, key: str) -> float | None:
        """Seconds until `key` may make another request, or None if allowed now."""
        if not self.enabled:
            return None
        now = self._clock()
        hits = self._prune(key, now)
        if len(hits) < self.limit:
            return None
        return max(hits[0] + self.window - now, 0.0)

    def hit(self, key: str) -> None:
        """Record a request. Call only after `retry_after` returned None."""
        if not self.enabled:
            return
        now = self._clock()
        if key not in self._hits and len(self._hits) >= self.max_keys:
            self._evict(now)
        self._hits.setdefault(key, deque()).append(now)

    def _evict(self, now: float) -> None:
        for key in list(self._hits):
            self._prune(key, now)
        # Still full (many active clients): drop the least recently seen key.
        while len(self._hits) >= self.max_keys:
            oldest = min(self._hits, key=lambda k: self._hits[k][-1])
            del self._hits[oldest]
