"""Run one approved weather extension while the local explorer stays available."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING
from uuid import uuid4

import duckdb
import httpx

from sunward.features.climate.adapters.archive import fetch_grid_tile_with_retries
from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import IFS_MODEL
from sunward.features.explorer.adapters.checks import ENDPOINT, REVISION
from sunward.features.explorer.adapters.gaps import Batch, Plan, Scope, point, preview

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache


@dataclass(frozen=True)
class Progress:
    """Count work in unique cell-days, including incomplete publications."""

    id: str = ""
    state: str = "idle"
    total: int = 0
    written: int = 0
    remaining: int = 0
    failed: int = 0
    queued: int = 0
    active: int = 0
    message: str = ""


class Jobs:
    """Cooperate with the CLI writer lock and publish only validated native cells."""

    def __init__(self, cache: ParquetCache, publication: Lock) -> None:
        self.cache = cache
        self.publication = publication
        self._lock = Lock()
        self._pause = Event()
        self._thread: Thread | None = None
        self._progress = Progress()
        self._approved: Plan | None = None

    def status(self) -> dict[str, object]:
        """Return a single immutable progress snapshot."""
        return asdict(self._progress)

    def wait(self) -> None:
        """Finish a batch before closing the local process."""
        if self._thread:
            self._thread.join()

    def pause(self) -> None:
        """Never interrupt an atomic file replacement."""
        self._pause.set()

    def start(self, plan: Plan) -> None:
        """Reject a duplicate start or empty proposal."""
        with self._lock:
            if self._progress.state in {"queued", "active", "paused"} or not plan.missing:
                msg = "Finish the current download or check coverage again."
                raise ValueError(msg)
            self._approved = plan
            self._launch(Progress(uuid4().hex, "queued", plan.missing, 0, plan.missing, queued=plan.missing))

    def resume(self) -> None:
        """Retry only missing cell-days within the previous approval."""
        with self._lock:
            if self._progress.state not in {"paused", "failed"} or not self._approved:
                msg = "No resumable download."
                raise ValueError(msg)
            self._launch(
                replace(self._progress, state="queued", failed=0, active=0, queued=self._progress.remaining, message="")
            )

    def _launch(self, progress: Progress) -> None:
        self._pause.clear()
        self._progress = progress
        self._thread = Thread(target=self._run, name="sunward-weather")
        self._thread.start()

    def close(self) -> None:
        """Leave outstanding work paused when the local server exits."""
        self.pause()
        self.wait()

    def _checked(self, approved: Plan) -> Plan:
        current = preview(self.cache, approved.scope)
        if not contained(current, approved):
            msg = "The download would exceed the approved scope. Check coverage again."
            raise ValueError(msg)
        return current

    def _run(self) -> None:
        try:
            if not self._approved:
                return
            with self.cache.lock_import():
                current = self._checked(self._approved)
                self._progress = replace(
                    self._progress,
                    remaining=current.missing,
                    queued=current.missing,
                    written=self._progress.total - current.missing,
                )
                if current.missing:
                    self.cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
                    self._transfer(current)
        except (ValueError, OSError, duckdb.Error) as exc:
            self._progress = replace(
                self._progress, state="failed", failed=self._progress.remaining, queued=0, active=0, message=str(exc)
            )
            return
        phase = "complete" if not self._progress.remaining else "paused" if self._pause.is_set() else "failed"
        self._progress = replace(self._progress, state=phase, active=0)

    def _transfer(self, plan: Plan) -> None:
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            for batch in plan.batches:
                if self._pause.is_set():
                    break
                self._progress = replace(
                    self._progress, state="active", active=batch.days, queued=self._progress.queued - batch.days
                )
                try:
                    written = self._publish(client, batch)
                    message = "" if written == batch.days else "Some weather fields are missing."
                except ArchiveError as exc:
                    written = 0
                    message = str(exc)
                old = self._progress
                self._progress = replace(
                    old,
                    active=0,
                    written=old.written + written,
                    remaining=old.remaining - written,
                    failed=old.failed + batch.days - written,
                    message=message or old.message,
                )
                if written != batch.days:
                    break

    def _publish(self, client: httpx.Client, batch: Batch) -> int:
        locations = tuple(point(key) for key in batch.cells)
        received = fetch_grid_tile_with_retries(client, httpx.URL(ENDPOINT), locations, batch.period, model=IFS_MODEL)
        with self.publication:
            partial = False
            for location in locations:
                result = received[location.latitude, location.longitude]
                self.cache.save(location, ENDPOINT, result)
                partial |= result.status != "complete"
        if partial:
            return preview(self.cache, Scope(self.cache.dataset, batch.cells, (batch.period,))).cached
        return batch.days


def contained(current: Plan, approved: Plan) -> bool:
    """Reject expansion even if a different area now has identical gap totals."""
    if current.scope != approved.scope or current.missing > approved.missing:
        return False
    if current.batches == approved.batches:
        return True
    allowed: dict[str, list] = {}
    for batch in approved.batches:
        for cell in batch.cells:
            allowed.setdefault(cell, []).append(batch.period)
    return all(
        any(p.start <= b.period.start <= b.period.end <= p.end for p in allowed.get(key, ()))
        for b in current.batches
        for key in b.cells
    )
