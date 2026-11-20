from app.core.rate_limit import SlidingWindowLimiter


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_allows_up_to_limit_then_blocks():
    clock = Clock()
    limiter = SlidingWindowLimiter(2, 60, clock=clock)
    for _ in range(2):
        assert limiter.retry_after("a") is None
        limiter.hit("a")
    clock.now += 10
    assert limiter.retry_after("a") == 50.0
    assert limiter.retry_after("b") is None  # other clients unaffected


def test_window_slides():
    clock = Clock()
    limiter = SlidingWindowLimiter(1, 60, clock=clock)
    limiter.hit("a")
    clock.now += 60
    assert limiter.retry_after("a") is None


def test_zero_limit_disables():
    limiter = SlidingWindowLimiter(0, 60)
    for _ in range(100):
        limiter.hit("a")
    assert limiter.retry_after("a") is None


def test_key_count_is_bounded():
    clock = Clock()
    limiter = SlidingWindowLimiter(5, 60, max_keys=3, clock=clock)
    for i in range(10):
        clock.now += 1
        limiter.hit(f"client-{i}")
    assert len(limiter._hits) <= 3
    assert "client-9" in limiter._hits


def test_expired_keys_are_evicted_first():
    clock = Clock()
    limiter = SlidingWindowLimiter(5, 60, max_keys=2, clock=clock)
    limiter.hit("old")
    clock.now += 61
    limiter.hit("a")
    limiter.hit("b")
    assert set(limiter._hits) == {"a", "b"}
