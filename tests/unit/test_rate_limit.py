"""The token-bucket rate limiter and client identification."""

from starlette.requests import Request

from app.core.rate_limit import RateLimiter, client_key


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_allows_capacity_then_blocks() -> None:
    limiter = RateLimiter(capacity=3, clock=FakeClock())

    assert [limiter.allow("a") for _ in range(4)] == [True, True, True, False]


def test_tokens_refill_over_time() -> None:
    clock = FakeClock()
    limiter = RateLimiter(capacity=2, period_seconds=60, clock=clock)
    limiter.allow("a")
    limiter.allow("a")

    assert limiter.allow("a") is False
    clock.now = 30  # one token back (2 per 60 s)
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False


def test_clients_are_limited_independently() -> None:
    limiter = RateLimiter(capacity=1, clock=FakeClock())

    assert limiter.allow("a") is True
    assert limiter.allow("b") is True
    assert limiter.allow("a") is False


def test_memory_is_bounded() -> None:
    limiter = RateLimiter(capacity=1, max_clients=2, clock=FakeClock())
    for client in ("a", "b", "c"):
        limiter.allow(client)

    assert limiter.allow("a") is True  # "a" was evicted, so it starts with a fresh bucket


def test_retry_after_matches_refill_rate() -> None:
    assert RateLimiter(capacity=10, period_seconds=60).retry_after_seconds() == 6


def make_request(forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": ("9.9.9.9", 1234)})


def test_direct_connection_uses_socket_address() -> None:
    assert client_key(make_request("1.1.1.1"), trusted_proxy_hops=0) == "9.9.9.9"


def test_proxy_address_is_taken_from_the_trusted_end() -> None:
    request = make_request("6.6.6.6, 1.1.1.1")  # first entry was forged by the client

    assert client_key(request, trusted_proxy_hops=1) == "1.1.1.1"


def test_more_hops_than_entries_uses_first_entry() -> None:
    assert client_key(make_request("1.1.1.1"), trusted_proxy_hops=2) == "1.1.1.1"


def test_missing_client_is_handled() -> None:
    request = Request({"type": "http", "headers": [], "client": None})

    assert client_key(request, trusted_proxy_hops=0) == "unknown"
