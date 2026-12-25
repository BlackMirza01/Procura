import pytest
from app.ratelimit import AttemptLimiter
from fastapi import HTTPException


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_blocks_after_max_attempts_and_recovers_after_window():
    clock = FakeClock()
    limiter = AttemptLimiter(max_attempts=3, window_seconds=60, clock=clock)
    for _ in range(3):
        limiter.check("k")
        limiter.record("k")
    with pytest.raises(HTTPException) as exc:
        limiter.check("k")
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) >= 1

    clock.now += 61
    limiter.check("k")


def test_reset_clears_the_counter():
    limiter = AttemptLimiter(max_attempts=1, window_seconds=60, clock=FakeClock())
    limiter.record("k")
    limiter.reset("k")
    limiter.check("k")


def test_keys_are_independent():
    limiter = AttemptLimiter(max_attempts=1, window_seconds=60, clock=FakeClock())
    limiter.record("a")
    limiter.check("b")
