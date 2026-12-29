"""Throttling for repeated failed sign-ins (password guessing).

In-memory, which is enough for how this app runs: one process per
deployment (see the Dockerfile's single uvicorn worker). State resets on
restart, which only ever errs towards letting someone try again.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class FailureLimiter:
    """Allows at most `max_failures` failures per key within any
    `window_seconds`; past that, the key is blocked until its oldest
    failure in the window ages out."""

    def __init__(self, max_failures: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        failures = self._failures[key]
        while failures and now - failures[0] >= self.window_seconds:
            failures.popleft()
        if not failures:
            del self._failures[key]
            return deque()
        return failures

    def retry_after(self, key: str) -> int:
        """Seconds until `key` may try again; 0 if it may now."""
        with self._lock:
            now = self._clock()
            failures = self._prune(key, now)
            if len(failures) < self.max_failures:
                return 0
            return max(1, math.ceil(failures[0] + self.window_seconds - now))

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            self._prune(key, now)
            self._failures[key].append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


WINDOW_SECONDS = 15 * 60
# Per account: plenty for someone mistyping their own password, far too
# few for guessing it.
login_failures_by_email = FailureLimiter(max_failures=10, window_seconds=WINDOW_SECONDS)
# Per client address: catches one source trying many accounts. Higher, as
# several people can share an address (an office, a NAT).
login_failures_by_ip = FailureLimiter(max_failures=50, window_seconds=WINDOW_SECONDS)
