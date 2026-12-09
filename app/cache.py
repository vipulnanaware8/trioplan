"""Small in-memory LRU cache with expiry, used to avoid repeat model calls for identical input.

No user data leaves the process, and entries expire after a few minutes.
"""

import hashlib
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import date

from app.models.request import EventRequest


class TTLCache[V]:
    """Least-recently-used cache whose entries expire after `ttl_seconds`."""

    def __init__(
        self,
        *,
        max_entries: int = 128,
        ttl_seconds: float = 600.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._entries: OrderedDict[str, tuple[float, V]] = OrderedDict()
        self._max_entries = max_entries
        self._ttl = ttl_seconds
        self._clock = clock

    def get(self, key: str) -> V | None:
        """Return the cached value, or None if missing or expired."""
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if self._clock() >= expires_at:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return value

    def set(self, key: str, value: V) -> None:
        """Store a value, evicting the least recently used entry when full."""
        self._entries[key] = (self._clock() + self._ttl, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)


def plan_cache_key(request: EventRequest, today: date) -> str:
    """Stable key for a request on a given day (due dates depend on today)."""
    payload = f"{today.isoformat()}|{request.model_dump_json()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
