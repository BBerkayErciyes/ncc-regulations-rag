from app.ratelimit import RateLimiter


def test_each_client_has_its_own_sliding_window():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])

    assert limiter.seconds_to_wait("a") == 0
    now[0] = 40
    assert limiter.seconds_to_wait("a") == 0
    assert limiter.seconds_to_wait("a") == 20
    assert limiter.seconds_to_wait("b") == 0

    now[0] = 60  # the first request is a minute old, the second is not
    assert limiter.seconds_to_wait("a") == 0
    assert limiter.seconds_to_wait("a") == 40


def test_old_clients_are_forgotten():
    now = [0.0]
    limiter = RateLimiter(1, clock=lambda: now[0])
    limiter.seconds_to_wait("a")
    now[0] = 61
    limiter.seconds_to_wait("b")
    assert list(limiter._requests) == ["b"]


def test_zero_turns_the_limit_off():
    limiter = RateLimiter(0)
    assert [limiter.seconds_to_wait("a") for _ in range(50)] == [0] * 50
