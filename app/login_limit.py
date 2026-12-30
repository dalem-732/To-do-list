import os
import threading
import time
from collections import OrderedDict, deque

DEFAULT_LOGIN_LIMIT = 10
DEFAULT_LOGIN_WINDOW = 300.0
MAX_LOGIN_BUCKETS = 10000


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return max(1.0, float(os.environ.get(name, default)))
    except ValueError:
        return default


class LoginAttemptLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: OrderedDict[str, deque[float]] = OrderedDict()

    @property
    def limit(self) -> int:
        return _env_int("LOGIN_RATE_LIMIT", DEFAULT_LOGIN_LIMIT)

    @property
    def window(self) -> float:
        return _env_float("LOGIN_RATE_LIMIT_WINDOW", DEFAULT_LOGIN_WINDOW)

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._failures.get(key)
        if bucket is None:
            return deque()
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()
        if not bucket:
            self._failures.pop(key, None)
        return bucket

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            if len(bucket) < self.limit:
                return 0
            return max(1, int(self.window - (now - bucket[0])) + 1)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            if key not in self._failures:
                self._failures[key] = bucket
            bucket.append(now)
            self._failures.move_to_end(key)
            while len(self._failures) > MAX_LOGIN_BUCKETS:
                self._failures.popitem(last=False)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


login_limiter = LoginAttemptLimiter()
