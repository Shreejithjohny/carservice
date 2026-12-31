"""
Calls to services we don't control (OpenStreetMap, OSRM, Google, Razorpay, push services).

A slow or broken one must not take the site down with it, so every call has a timeout and goes through
  * retries with growing, randomised pauses, only for failures that may pass by themselves
  * a circuit breaker: after 5 failures in a row, calls fail at once for 30 seconds
  * a limit on how many server threads may wait for lookups at the same time (fetch_json)
"""
import json
import logging
import random
import threading
import time
import urllib.error
import urllib.request

from django.core.cache import cache

logger = logging.getLogger(__name__)

# Of the 4 threads each web worker has (gunicorn.conf.py), the rest stay free for everything else
MAX_WAITING_LOOKUPS = 2
_lookups = threading.BoundedSemaphore(MAX_WAITING_LOOKUPS)


class ExternalServiceError(Exception):
    """The service can't be used right now."""


class TransientError(Exception):
    """Raise this from a call to say that trying again may work."""


class CircuitBreaker:
    def __init__(self, name: str, max_failures: int = 5, open_seconds: float = 30):
        self.name, self.max_failures, self.open_seconds = name, max_failures, open_seconds
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self._failures = 0
        self._open_until = 0.0

    def check(self) -> None:
        """Raises while open. When the pause is over, lets one call through to test the service."""
        with self._lock:
            if self._failures < self.max_failures:
                return
            now = time.monotonic()
            if now < self._open_until:
                raise ExternalServiceError(f"{self.name} is paused after repeated failures")
            self._open_until = now + self.open_seconds

    def record(self, ok: bool) -> None:
        with self._lock:
            if ok:
                self._failures = 0
                return
            self._failures += 1
            if self._failures >= self.max_failures:
                self._open_until = time.monotonic() + self.open_seconds
                logger.error("%s failed %s times in a row; pausing calls for %ss", self.name, self._failures, self.open_seconds)


_breakers: dict[str, CircuitBreaker] = {}


def breaker(name: str) -> CircuitBreaker:
    return _breakers.setdefault(name, CircuitBreaker(name))


def call(name: str, func, attempts: int = 1, first_pause: float = 0.3):
    """
    Runs func(). A TransientError is retried up to `attempts` times in total, then becomes
    ExternalServiceError. Any other exception means the service did answer, and passes through.
    """
    circuit = breaker(name)
    circuit.check()
    for attempt in range(1, attempts + 1):
        try:
            result = func()
        except TransientError as exc:
            if attempt < attempts:
                # Randomised, so many requests that failed together don't all come back together
                time.sleep(first_pause * 2 ** (attempt - 1) * random.uniform(0.5, 1.5))  # noqa: S311
                continue
            circuit.record(ok=False)
            raise ExternalServiceError(f"{name}: {exc}") from exc
        except Exception:
            circuit.record(ok=True)
            raise
        circuit.record(ok=True)
        return result


def wait_for_turn(name: str, max_wait: float = 3.0) -> None:
    """At most one call per second to `name` from all web workers together, as free services ask."""
    deadline = time.monotonic() + max_wait
    while True:
        now = time.time()
        if cache.add(f"turn:{name}:{int(now)}", 1, timeout=5):
            return
        pause = 1.01 - now % 1
        if time.monotonic() + pause > deadline:
            raise ExternalServiceError(f"{name}: too many lookups waiting")
        time.sleep(pause)


def fetch_json(name: str, url: str, headers: dict, timeout: float = 4, attempts: int = 2, one_per_second: bool = False):
    """GETs JSON for a visitor who is waiting. Raises ExternalServiceError for any failure."""

    def get():
        if one_per_second:
            wait_for_turn(name)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:
                raise TransientError(f"HTTP {exc.code}") from None
            raise ExternalServiceError(f"{name}: HTTP {exc.code}") from None
        except (OSError, ValueError) as exc:
            raise TransientError(type(exc).__name__) from None

    if not _lookups.acquire(blocking=False):
        raise ExternalServiceError(f"{name}: too many lookups waiting")
    try:
        return call(name, get, attempts)
    finally:
        _lookups.release()
