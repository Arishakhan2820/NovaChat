import pytest

from app.exceptions import TooManyRequestsError
from app.utils.rate_limit import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_max_then_blocks() -> None:
    limiter = RateLimiter("t1", max_requests=3, window_seconds=60, clock=FakeClock())
    for _ in range(3):
        limiter.check("ip-1")
    with pytest.raises(TooManyRequestsError) as exc:
        limiter.check("ip-1")
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) >= 1


def test_window_expiry_frees_capacity() -> None:
    clock = FakeClock()
    limiter = RateLimiter("t2", max_requests=1, window_seconds=60, clock=clock)
    limiter.check("ip-1")
    with pytest.raises(TooManyRequestsError):
        limiter.check("ip-1")
    clock.now += 61
    limiter.check("ip-1")  # allowed again


def test_keys_are_independent() -> None:
    limiter = RateLimiter("t3", max_requests=1, window_seconds=60, clock=FakeClock())
    limiter.check("ip-1")
    limiter.check("ip-2")  # different client, unaffected


def test_blocked_requests_do_not_extend_the_ban() -> None:
    clock = FakeClock()
    limiter = RateLimiter("t4", max_requests=1, window_seconds=60, clock=clock)
    limiter.check("ip-1")
    for _ in range(5):
        clock.now += 10
        with pytest.raises(TooManyRequestsError):
            limiter.check("ip-1")
    clock.now += 11  # 61s after the only recorded hit
    limiter.check("ip-1")
