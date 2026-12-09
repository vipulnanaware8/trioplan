"""T25: the TTL cache and its request keys."""

from datetime import timedelta

from app.cache import TTLCache, plan_cache_key
from tests.factories import TODAY, make_request


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_t25_hit_then_expiry() -> None:
    clock = FakeClock()
    cache = TTLCache[str](ttl_seconds=10, clock=clock)

    cache.set("k", "plan")
    assert cache.get("k") == "plan"

    clock.now = 10
    assert cache.get("k") is None
    assert len(cache) == 0


def test_missing_key_returns_none() -> None:
    assert TTLCache[str]().get("nope") is None


def test_least_recently_used_entry_is_evicted() -> None:
    cache = TTLCache[int](max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")  # "a" is now most recently used

    cache.set("c", 3)

    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_cache_key_is_stable_and_input_sensitive() -> None:
    key = plan_cache_key(make_request(), TODAY)

    assert key == plan_cache_key(make_request(), TODAY)
    assert key != plan_cache_key(make_request(guests=51), TODAY)
    assert key != plan_cache_key(make_request(), TODAY + timedelta(days=1))
    assert len(key) == 64
