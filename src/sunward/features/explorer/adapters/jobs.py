"""Run one approved weather extension while the local explorer stays available."""

from __future__ import annotations

from dataclasses import asdict, replace
from itertools import batched, groupby
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING
from uuid import uuid4

import duckdb
import httpx

from sunward import diagnostics
from sunward.features.climate.adapters.archive import fetch_grid_tile_with_retries
from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import IFS_MODEL, ArchiveResult, Location, Period
from sunward.features.explorer.adapters.gaps import point, preview
from sunward.features.explorer.adapters.journal import Journal, JournalChangedError, Progress
from sunward.features.explorer.domain.downloads import ENDPOINT, REVISION, Batch, Plan, Scope, contained

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache


_FAILURES = {
    "lock": "Cannot lock the dataset. Check permissions or wait for a writer already using it.",
    "coverage": "Cannot verify coverage. The request may exceed the approved scope. Check coverage again.",
    "checkpoint": "Cannot save progress. Check disk space and permissions before retrying.",
    "binding": "Cannot bind the weather cache. Check the dataset and archive revision.",
    "transfer": "Cannot transfer weather. Check connectivity and retry.",
    "publish": "Cannot publish weather. Check disk space, permissions and cached observations.",
}


def _archive_message(error: ArchiveError) -> str:
    if error.status == "http_error":
        return f"The archive returned HTTP {error.http_status}. Check the service before retrying."
    if error.status == "unreachable":
        return "Cannot reach the archive. Check connectivity and retry."
    return "The archive response could not be used. Check the archive and requested dates."


def _record(event: diagnostics.Event, progress: Progress) -> None:
    event.outcome = progress.state
    if progress.state != "invalid":
        event.job_id = progress.id
        event.written = progress.written
        event.remaining = progress.remaining


class Jobs:
    """Cooperate with the CLI writer lock and publish only validated native cells."""

    def __init__(self, cache: ParquetCache, publication: Lock) -> None:
        self.cache = cache
        self.publication = publication
        self._lock = Lock()
        self._pause = Event()
        self._thread: Thread | None = None
        self._progress = Progress()
        self._stage = "lock"
        self._approved: Plan | None = None
        self.journal = Journal(cache.directory)
        with diagnostics.observe(diagnostics.Event("sunward.recovery", "restore")) as event:
            self._restore()
            if self._progress.state == "idle":
                event.outcome = "skip"
            else:
                _record(event, self._progress)

    def _restore(self) -> None:
        try:
            with diagnostics.failure_stage("checkpoint"):
                item = self.journal.load()
            if item is None:
                return
            progress, approved = item
            # Earlier journals may contain raw provider or filesystem error text.
            progress = replace(progress, message="")
            self._progress = progress
            with diagnostics.failure_stage("coverage"):
                if progress.state == "complete":
                    if not self.cache.files():
                        self._progress = Progress()
                    else:
                        self._approved = approved
                    return
                current = self._checked(approved)
            state = "paused" if current.missing else "complete"
            failed = min(progress.failed, current.missing)
            self._progress = replace(
                progress,
                state=state,
                active=0,
                remaining=current.missing,
                written=approved.missing - current.missing,
                queued=current.missing - failed,
                failed=failed,
            )
            self._approved = approved
        except (ValueError, OSError, KeyError, TypeError, duckdb.Error):
            self._progress = Progress(
                state="invalid", message="Recovery unavailable. Forget the download and check coverage again."
            )

    def discard(self) -> None:
        """Forget a stopped job without deleting any published measurements."""
        with self._lock:
            if self._progress.state in {"active", "queued"}:
                msg = "Pause the download first."
                raise ValueError(msg)
            if self.journal.state.exists():
                with self.cache.lock_import():
                    self.journal.clear()
            self._progress = Progress()
            self._approved = None

    def status(self) -> dict[str, object]:
        """Copy cumulative job counts and their matching approved scope.

        Written days include work already covered when the worker resumed.
        A failed local write can leave more data on disk than this snapshot shows.
        """
        with self._lock:
            status = asdict(self._progress)
            approved = self._approved
        if approved:
            scope = approved.scope
            status.update(dataset=scope.dataset, cells=len(scope.cells), periods=scope.periods, revision=scope.revision)
        return status

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the worker and return whether it stopped before the timeout."""
        if self._thread:
            self._thread.join(timeout)
            return not self._thread.is_alive()
        return True

    def start_or_resume(self, plan: Plan) -> None:
        """Resume the same CLI selection without displacing another paused download."""
        if self._progress.state == "invalid":
            raise ValueError(self._progress.message)
        if self._progress.state == "paused":
            if self._approved is None or self._approved.scope != plan.scope:
                msg = "Another download is paused. Resume its original selection or forget it in the explorer."
                raise ValueError(msg)
            self.resume()
        else:
            self.start(plan)

    def pause(self) -> None:
        """Request a pause after the current request and any pending publication."""
        self._pause.set()

    def start(self, plan: Plan) -> None:
        """Queue approved gaps. A successful return only acknowledges launch.

        The worker rechecks scope and obtains the dataset lock before retrieval.
        Read status for the outcome, including any partially published work.
        """
        with self._lock:
            if self._progress.state in {"queued", "active", "paused"} or not plan.missing:
                msg = "Finish the current download or check coverage again."
                raise ValueError(msg)
            self._approved = plan
            self._launch("start", Progress(uuid4().hex, "queued", plan.missing, 0, plan.missing, queued=plan.missing))

    def resume(self) -> None:
        """Retry only missing cell-days within the previous approval."""
        with self._lock:
            if self._progress.state not in {"paused", "failed"} or not self._approved:
                msg = "No resumable download."
                raise ValueError(msg)
            self._launch(
                "resume",
                replace(
                    self._progress, state="queued", failed=0, active=0, queued=self._progress.remaining, message=""
                ),
            )

    def _launch(self, operation: str, progress: Progress) -> None:
        self._pause.clear()
        self._progress = progress
        if event := diagnostics.current():
            event.job_id = progress.id
        self._thread = Thread(target=self._run, args=(operation,), name="sunward-weather")
        self._thread.start()

    def close(self) -> None:
        """Leave outstanding work paused when the local server exits."""
        self.pause()
        self.wait()

    def _checked(self, approved: Plan) -> Plan:
        current = preview(self.cache, approved.scope)
        if current.missing > self._progress.remaining or not contained(current, approved):
            msg = "The download would exceed the approved scope. Check coverage again."
            raise ValueError(msg)
        return current

    def _run(self, operation: str) -> None:
        if not self._approved:
            return
        with diagnostics.observe(diagnostics.Event("sunward.download", operation)) as event:
            event.job_id = self._progress.id
            finished = self._execute(self._approved, event)
            _record(event, finished)
            self._progress = finished

    def _execute(self, approved: Plan, event: diagnostics.Event) -> Progress:
        self._stage = "lock"
        try:
            with self.cache.lock_import():
                self._stage = "coverage"
                current = self._checked(approved)
                self._progress = replace(
                    self._progress,
                    remaining=current.missing,
                    queued=current.missing,
                    written=self._progress.total - current.missing,
                )
                self._stage = "checkpoint"
                self.journal.begin(approved, self._progress)
                if current.missing:
                    self._stage = "binding"
                    self.cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
                    self._stage = "transfer"
                    self._transfer(current)
                phase = "complete" if not self._progress.remaining else "paused" if self._pause.is_set() else "failed"
                finished = replace(self._progress, state=phase, active=0)
                self._stage = "checkpoint"
                self.journal.save(finished)
        except (ValueError, OSError, duckdb.Error) as exc:
            event.cause = self._stage
            message = str(exc) if isinstance(exc, JournalChangedError) else _FAILURES[self._stage]
            return replace(
                self._progress, state="failed", failed=self._progress.remaining, queued=0, active=0, message=message
            )
        return finished

    def _transfer(self, plan: Plan) -> None:
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            client.event_hooks["request"].append(self._record_attempt)
            ordered = sorted(plan.batches, key=lambda b: b.cells)
            for _, items in groupby(ordered, key=lambda b: b.cells):
                for group in batched(items, 9, strict=False):
                    if self._pause.is_set() or self._progress.failed:
                        return
                    self._group(client, group)

    def _group(self, client: httpx.Client, group: tuple[Batch, ...]) -> None:
        # Keep requests contiguous and independently pauseable. Publish up to nine
        # complete periods together to avoid rewriting the same cell after each year.
        locations = tuple(point(key) for key in group[0].cells)
        pending: dict[Location, ArchiveResult] = {}
        periods: list[Period] = []
        message = ""
        for batch in group:
            previous = self._progress
            self._progress = replace(
                previous, state="active", active=previous.active + batch.days, queued=previous.queued - batch.days
            )
            try:
                received = fetch_grid_tile_with_retries(
                    client, httpx.URL(ENDPOINT), locations, batch.period, model=IFS_MODEL
                )
            except ArchiveError as exc:
                if event := diagnostics.current():
                    event.cause = "timeout" if isinstance(exc.__cause__, httpx.TimeoutException) else "archive"
                message = _archive_message(exc)
                break
            finally:
                retries = max(0, self._progress.attempts - previous.attempts - 1)
                if retries:
                    self._progress = replace(self._progress, retries=previous.retries + retries)
            periods.append(batch.period)
            if any(r.status != "complete" for r in received.values()):
                if event := diagnostics.current():
                    event.cause = "incomplete_response"
                message = "Some weather fields are missing."
            for location in locations:
                result = received[location.latitude, location.longitude]
                if location in pending:
                    old = pending[location]
                    result = replace(
                        result,
                        rows=old.rows | result.rows,
                        expected=old.expected + result.expected,
                        units=result.units | old.units,
                    )
                pending[location] = result
            if self._pause.is_set() or message:
                break
        self._stage = "publish"
        written = self._publish(pending, tuple(periods))
        old = self._progress
        self._progress = replace(
            old,
            active=0,
            written=old.written + written,
            remaining=old.remaining - written,
            failed=old.active - written,
            message=message,
        )
        self._stage = "checkpoint"
        self.journal.save(self._progress)
        self._stage = "transfer"

    def _record_attempt(self, _request: httpx.Request) -> None:
        self._progress = replace(self._progress, attempts=self._progress.attempts + 1)

    def _publish(self, received: dict[Location, ArchiveResult], periods: tuple[Period, ...]) -> int:
        with diagnostics.publication_lock(self.publication):
            for location, result in received.items():
                self.cache.save(location, ENDPOINT, result)
        if any(result.status != "complete" for result in received.values()):
            return preview(
                self.cache, Scope(self.cache.dataset, tuple(p.location_id for p in received), periods)
            ).cached
        return sum(len(result.rows) for result in received.values())
