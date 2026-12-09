"""Per-client token-bucket rate limiting, with no external dependency.

Protects the Gemini quota and cost from abuse. State is in memory, which suits a small number
of Cloud Run instances; each instance limits independently.
"""

import time
from collections import OrderedDict
from collections.abc import Callable

from starlette.requests import Request


class RateLimiter:
    """Allow `capacity` requests per client, refilled evenly over `period_seconds`."""

    def __init__(
        self,
        *,
        capacity: int,
        period_seconds: float = 60.0,
        max_clients: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._capacity = float(capacity)
        self._refill_per_second = capacity / period_seconds
        self._max_clients = max_clients
        self._clock = clock
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def allow(self, client: str) -> bool:
        """Take one token for the client; return False when none are left."""
        now = self._clock()
        tokens, updated = self._buckets.get(client, (self._capacity, now))
        tokens = min(self._capacity, tokens + (now - updated) * self._refill_per_second)
        allowed = tokens >= 1
        self._buckets[client] = (tokens - 1 if allowed else tokens, now)
        self._buckets.move_to_end(client)
        while len(self._buckets) > self._max_clients:
            self._buckets.popitem(last=False)
        return allowed

    def retry_after_seconds(self) -> int:
        """Seconds until a client with an empty bucket regains one token."""
        return max(1, round(1 / self._refill_per_second))


def client_key(request: Request, trusted_proxy_hops: int) -> str:
    """Identify the client for rate limiting.

    Behind a proxy, the client address is the entry the trusted proxy appended to
    X-Forwarded-For. Earlier entries can be forged by the client, so they are ignored.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if trusted_proxy_hops and forwarded:
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        if hops:
            return hops[-min(trusted_proxy_hops, len(hops))]
    return request.client.host if request.client else "unknown"
