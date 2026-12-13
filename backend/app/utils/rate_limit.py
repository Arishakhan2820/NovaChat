"""Small in-memory sliding-window rate limiter (no extra dependency).

Limitation: state lives in process memory, so limits are per worker and reset on
restart. For multi-worker/production scale, swap `_hits` for Redis.
Only *allowed* requests are recorded, so a blocked client cannot extend its own ban.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

from app.exceptions import TooManyRequestsError

_MAX_TRACKED_KEYS = 10_000
_registry: list["RateLimiter"] = []


def client_ip(request: Request) -> str:
    # NOTE: behind a reverse proxy this is the proxy's IP unless the proxy is trusted
    # and X-Forwarded-For is parsed (deployment concern, see README limitations).
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(
        self,
        scope: str,
        max_requests: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.scope = scope
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        _registry.append(self)

    def check(self, key: str) -> None:
        """Record a hit for `key` or raise TooManyRequestsError."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.max_requests:
                raise TooManyRequestsError(math.ceil(hits[0] + self.window_seconds - now))
            hits.append(now)
            if len(self._hits) > _MAX_TRACKED_KEYS:
                self._purge(cutoff)

    def _purge(self, cutoff: float) -> None:
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def __call__(self, request: Request) -> None:
        """Use as a FastAPI dependency: `Depends(limiter)`."""
        self.check(client_ip(request))


def reset_all_rate_limiters() -> None:
    """Clear every limiter (used by tests)."""
    for limiter in _registry:
        limiter.reset()
