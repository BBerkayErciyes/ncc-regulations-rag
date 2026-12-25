import math
import time
from collections import deque
from collections.abc import Callable
from threading import Lock

WINDOW_SECONDS = 60


class RateLimiter:
    """Allows each client a number of requests in any 60 seconds.

    The counts are in memory, so they are per process and are lost on a restart.
    """

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}
        self._lock = Lock()

    def seconds_to_wait(self, client: str) -> int:
        """0 when the request is allowed, which also counts it. A limit of 0 allows everything."""
        if not self._limit:
            return 0
        with self._lock:
            now = self._clock()
            self._forget(now - WINDOW_SECONDS)
            times = self._requests.setdefault(client, deque())
            if len(times) < self._limit:
                times.append(now)
                return 0
            return max(1, math.ceil(times[0] + WINDOW_SECONDS - now))

    def _forget(self, before: float) -> None:
        for client, times in list(self._requests.items()):
            while times and times[0] <= before:
                times.popleft()
            if not times:
                del self._requests[client]
