"""
Nonce store: generate unique nonces, validate once, expire after TTL.
In-memory — resets on restart. Fine for this use case.
"""

import secrets
import time
from threading import Lock


class NonceStore:
    def __init__(self, ttl: int = 300):
        self._nonces: dict[str, float] = {}  # nonce -> created_at
        self._lock = Lock()
        self.ttl = ttl

    def generate(self) -> str:
        nonce = secrets.token_urlsafe(32)
        with self._lock:
            self._nonces[nonce] = time.monotonic()
        return nonce

    def validate(self, nonce: str) -> bool:
        """Validate and consume nonce (one-time use)."""
        now = time.monotonic()
        with self._lock:
            created = self._nonces.pop(nonce, None)
            if created is None:
                return False
            if now - created > self.ttl:
                return False
            # Periodic cleanup of expired nonces
            if len(self._nonces) > 10_000:
                cutoff = now - self.ttl
                self._nonces = {k: v for k, v in self._nonces.items() if v > cutoff}
            return True


# Singleton
nonce_store = NonceStore()
