"""In-memory sliding-window rate limiter (20 requests/minute per user_id)."""

import math
import threading
import time
from collections import defaultdict, deque


class RateLimitExceededError(Exception):
    """Raised when a user exceeds the allowed request rate."""

    def __init__(self, retry_after: int):
        super().__init__("Rate limit exceeded. Maximum 20 requests per minute allowed.")
        self.retry_after = retry_after


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 20, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, user_id: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            q = self._hits[user_id]
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= self.max_requests:
                retry_after = max(1, math.ceil(q[0] + self.window_seconds - now))
                raise RateLimitExceededError(retry_after=retry_after)

            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
