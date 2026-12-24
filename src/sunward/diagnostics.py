"""Opt-in local workflow summaries. Never pass user text or exception messages."""

from __future__ import annotations

import json
import re
import sys
from asyncio import CancelledError
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from os import getenv
from time import perf_counter
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Generator
    from threading import Lock


@dataclass(slots=True)
class Event:
    """One local operation with optional measurements from its own call tree."""

    event: Literal["sunward.command", "sunward.http", "sunward.download", "sunward.recovery"]
    operation: str
    outcome: str = "failed"
    cause: str | None = None
    exit_code: int | None = None
    method: str | None = None
    status: int | None = None
    job_id: str | None = None
    written: int | None = None
    remaining: int | None = None
    cached: int | None = None
    missing: int | None = None
    expected_cells: int | None = None
    cached_cells: int | None = None
    complete_cells: int | None = None
    snapshot: Literal["hit", "rebuild"] | None = None
    wait_ms: float | None = None
    weather_ms: float | None = None
    attempts: int = 0
    retries: int = 0
    timeouts: int = 0
    transport_errors: int = 0
    http_errors: int = 0
    archive_ms: float = 0

    def emit(self, started: float) -> None:
        """Write one bounded JSON record on the local diagnostic stream."""
        # Never route third-party loggers (including HTTPX request URLs) here.
        if self.job_id is not None and not re.fullmatch("[0-9a-f]{32}", self.job_id):
            self.job_id = None
        values = {f.name: value for f in fields(self) if (value := getattr(self, f.name)) is not None}
        level = "INFO"
        if self.outcome == "failed":
            level = "ERROR"
        elif self.outcome in {"conflict", "degraded", "incomplete", "invalid"}:
            level = "WARNING"
        values.update(
            timestamp=datetime.now(UTC).isoformat(),
            level=level,
            elapsed_ms=elapsed_ms(started),
        )
        if self.event in {"sunward.command", "sunward.download"} or self.attempts:
            values["archive_ms"] = round(self.archive_ms, 3)
        else:
            for key in ("attempts", "retries", "timeouts", "transport_errors", "http_errors", "archive_ms"):
                del values[key]
        try:
            sys.stderr.write(json.dumps(values, separators=(",", ":"), allow_nan=False) + "\n")
        except (OSError, ValueError, AttributeError):
            # A closed or unavailable stderr cannot change the operation's outcome.
            return


def elapsed_ms(started: float) -> float:
    """Measure elapsed time with the same clock across worker threads."""
    return round((perf_counter() - started) * 1000, 3)


_active: ContextVar[Event | None] = ContextVar("sunward_event", default=None)


def current() -> Event | None:
    """Return the summary shared with this request's synchronous handlers."""
    return _active.get()


@contextmanager
def failure_stage(
    name: Literal["binding", "catalogue", "checkpoint", "coverage", "lock", "weather"],
) -> Generator[None]:
    """Identify a failing local operation without retaining exception text."""
    try:
        yield
    except Exception:
        if event := current():
            event.cause = name
        raise


@contextmanager
def publication_lock(lock: Lock) -> Generator[None]:
    """Sum acquisition time across all snapshot checks or writes in this operation."""
    event = current()
    started = perf_counter()
    with lock:
        if event:
            event.wait_ms = round((event.wait_ms or 0) + elapsed_ms(started), 3)
        yield


@contextmanager
def observe(event: Event) -> Generator[Event]:
    """Record one completion, preserving cancellation and propagating errors."""
    enabled = getenv("SUNWARD_DIAGNOSTICS") == "1"
    token = _active.set(event if enabled else None)
    started = perf_counter()
    try:
        yield event
    except (KeyboardInterrupt, CancelledError):
        event.outcome = "cancelled"
        raise
    finally:
        _active.reset(token)
        if enabled and event.outcome != "skip":
            event.emit(started)
