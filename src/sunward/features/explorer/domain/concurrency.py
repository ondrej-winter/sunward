"""Tune the prefetch window from completed cache writes and archive pressure."""

from typing import Literal

type Concurrency = int | Literal["auto"]
DEFAULT_CONCURRENCY = 8
MAX_CONCURRENCY = 32
_MIN_SAMPLE = 8
_MIN_GAIN = 1.05
_WRITER_BOUND = 0.05
_WAIT_BOUND = 0.20


class AdaptiveWindow:
    """Probe higher limits only while waiting for weather delays publication."""

    def __init__(self) -> None:
        self.limit = DEFAULT_CONCURRENCY
        self._probe: tuple[int, float] | None = None
        self._hold = 0
        self._backed_off = False
        self._reset_sample()

    def _reset_sample(self) -> None:
        self._batches = self._days = 0
        self._elapsed = self._waiting = 0.0

    def throttled(self) -> None:
        """Halve once for a burst of retryable errors. Let outstanding work drain."""
        if not self._backed_off:
            self.limit = max(1, self.limit // 2)
            self._backed_off = True
            self._probe = None
            self._hold = 2
            self._reset_sample()

    def published(self, *, batches: int, days: int, elapsed: float, waiting: float) -> None:
        """Include publication and checkpoint time when comparing saved cell-days per second."""
        self._batches += batches
        self._days += days
        self._elapsed += elapsed
        self._waiting += waiting
        if self._batches < max(_MIN_SAMPLE, 2 * self.limit) or self._elapsed <= 0:
            return
        rate = self._days / self._elapsed
        wait_fraction = self._waiting / self._elapsed
        self._reset_sample()
        self._backed_off = False
        if self._hold:
            self._hold -= 1
            return
        if self._probe:
            previous, baseline = self._probe
            self._probe = None
            if rate < baseline * _MIN_GAIN:
                self.limit = previous
                self._hold = 2
                return
        if wait_fraction > _WAIT_BOUND and self.limit < MAX_CONCURRENCY:
            self._probe = self.limit, rate
            self.limit = min(MAX_CONCURRENCY, self.limit * 2)
        elif wait_fraction < _WRITER_BOUND:
            self.limit = max(1, self.limit - max(1, self.limit // 4))
