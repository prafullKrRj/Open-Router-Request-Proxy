"""
In-memory sliding-window rate limiter.
Not shared across processes — good enough for single-instance or per-worker limiting.
For multi-instance, swap with Redis.
"""

import time
from collections import defaultdict
from threading import Lock
from django.conf import settings


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()
        self.window = 60  # seconds
        self.max_hits = settings.RATE_LIMIT_PER_MINUTE

    def is_allowed(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            timestamps = self._hits[key]
            # Prune old entries
            cutoff = now - self.window
            self._hits[key] = timestamps = [t for t in timestamps if t > cutoff]

            if len(timestamps) >= self.max_hits:
                return False
            timestamps.append(now)
            return True


# Singleton
limiter = RateLimiter()
