"""Small in-process rate limiters. One API process per firm (decision 19), so memory is enough."""

import threading
import time
from collections import defaultdict, deque


class SlidingWindow:
    """At most `limit` hits per `window` seconds per key."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= t - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(t)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class LoginThrottle:
    """Lockout with exponential backoff: after 5 failures 30 s, 60 s, 120 s ... up to 15 min."""

    FREE_ATTEMPTS = 5
    BASE_SECONDS = 30.0
    MAX_SECONDS = 900.0

    def __init__(self) -> None:
        self._fails: dict[str, int] = defaultdict(int)
        self._until: dict[str, float] = {}
        self._lock = threading.Lock()

    def locked_for(self, key: str, now: float | None = None) -> float:
        t = time.monotonic() if now is None else now
        with self._lock:
            return max(0.0, self._until.get(key, 0.0) - t)

    def failure(self, key: str, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        with self._lock:
            self._fails[key] += 1
            extra = self._fails[key] - self.FREE_ATTEMPTS
            if extra >= 0:
                self._until[key] = t + min(self.MAX_SECONDS, self.BASE_SECONDS * 2**extra)

    def success(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
            self._until.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._fails.clear()
            self._until.clear()


LOGIN = LoginThrottle()
LOGIN_IP = SlidingWindow(limit=30, window=300)
PUBLIC_TOKEN = SlidingWindow(limit=60, window=60)
