"""Small in-process sliding-window rate limiter.

Used for login failures (brute-force protection) and LLM-backed endpoints (cost
control). State lives in this process's memory: it resets on restart and is not
shared between workers. That is enough for this single-process deployment; a
multi-instance deployment would need a shared store (documented in SECURITY.md).
"""

import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        return q

    def retry_after(self, key: str) -> int:
        """Seconds until another event is allowed for key; 0 if allowed now."""
        with self._lock:
            now = time.monotonic()
            q = self._prune(key, now)
            if len(q) < self.max_events:
                return 0
            return max(1, int(q[0] + self.window - now) + 1)

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


# 5 failed logins per account per 5 minutes.
login_failures = SlidingWindowLimiter(5, 300)
# 20 LLM-backed requests per user per minute (policy questions, agent runs).
llm_requests = SlidingWindowLimiter(20, 60)


def enforce_llm_limit(user_id: int) -> None:
    """Raise 429 when a user exceeds the LLM request budget; otherwise count the request."""
    from fastapi import HTTPException

    key = f"user:{user_id}"
    wait = llm_requests.retry_after(key)
    if wait:
        raise HTTPException(429, "Too many AI requests. Try again shortly.", headers={"Retry-After": str(wait)})
    llm_requests.hit(key)
