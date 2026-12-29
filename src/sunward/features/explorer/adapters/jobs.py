"""Run one approved weather extension while the local explorer stays available."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import asdict, replace
from threading import Event, Lock, Thread
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

import duckdb
import httpx
from httpx import AsyncClient

from sunward import diagnostics
from sunward.features.climate.adapters.archive import RETRY_DELAYS, fetch_grid_tile_async
from sunward.features.climate.adapters.cache import ImportBusyError
from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import IFS_MODEL, ArchiveResult, Location, Period
from sunward.features.explorer.adapters.gaps import point, preview
from sunward.features.explorer.adapters.journal import Journal, JournalChangedError, Progress
from sunward.features.explorer.domain.concurrency import MAX_CONCURRENCY, AdaptiveWindow, Concurrency
from sunward.features.explorer.domain.downloads import ENDPOINT, REVISION, Batch, Plan, Scope, contained

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache


_PERIODS_PER_WRITE = 9
type Tile = dict[tuple[float, float], ArchiveResult]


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


def cancel_download(cache: ParquetCache) -> str:
    """Request a graceful stop or forget stopped work under the shared writer lock."""
    journal = Journal(cache.directory)
    if not cache.directory.exists():
        return "idle"
    try:
        with cache.lock_import():
            return "cancelled" if journal.forget_current() else "idle"
    except ImportBusyError:
        if journal.request_cancel():
            return "cancelling"
        raise


class Jobs:
    """Cooperate with the CLI writer lock and publish only validated native cells."""

    def __init__(
        self,
        cache: ParquetCache,
        publication: Lock,
        *,
        concurrency: Concurrency = 1,
        diagnostics_enabled: bool = False,
        archive_endpoint: str = ENDPOINT,
    ) -> None:
        if concurrency != "auto" and not 1 <= concurrency <= MAX_CONCURRENCY:
            msg = f"Concurrency must be auto or between 1 and {MAX_CONCURRENCY}."
            raise ValueError(msg)
        self.diagnostics_enabled = diagnostics_enabled
        # Docker reaches the same Tuks archive privately. Keep ENDPOINT for cache and journal identity.
        self._archive_endpoint = httpx.URL(archive_endpoint)
        self._window = AdaptiveWindow() if concurrency == "auto" else concurrency
        self.cache = cache
        self.publication = publication
        self._lock = Lock()
        self._pause = Event()
        self._thread: Thread | None = None
        self._progress = Progress()
        self._stage = "lock"
        self._approved: Plan | None = None
        self.journal = Journal(cache.directory)
        with diagnostics.observe(
            diagnostics.Event("sunward.recovery", "restore"), enabled=self.diagnostics_enabled
        ) as event:
            self._restore()
            if self._progress.state == "idle":
                event.outcome = "skip"
            else:
                _record(event, self._progress)

    @property
    def concurrency(self) -> int:
        """Current scheduling limit. Already scheduled requests drain after a reduction."""
        return self._window.limit if isinstance(self._window, AdaptiveWindow) else self._window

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
        except ValueError, OSError, KeyError, TypeError, duckdb.Error:
            self._progress = Progress(
                state="invalid", message="Recovery unavailable. Forget the download and check coverage again."
            )

    def discard(self) -> None:
        """Forget a stopped job without deleting any published measurements."""
        with self._lock:
            if self._progress.state in {"active", "queued"}:
                msg = "Pause the download first."
                raise ValueError(msg)
            if not self.journal.was_cleared() and self.journal.state.exists():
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
            if self._progress.state not in {"queued", "active"} and self.journal.was_cleared():
                self._progress = Progress()
                self._approved = None
            status = asdict(self._progress)
            if isinstance(self._window, AdaptiveWindow):
                status["concurrency_limit"] = self.concurrency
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
                msg = "Another download is paused. Resume its original selection or use prefetch --cancel."
                raise ValueError(msg)
            self.resume()
        else:
            self.start(plan)

    def pause(self) -> None:
        """Request a pause after outstanding requests and pending publications."""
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
        if isinstance(self._window, AdaptiveWindow):
            self._window = AdaptiveWindow()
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
        with diagnostics.observe(
            diagnostics.Event("sunward.download", operation), enabled=self.diagnostics_enabled
        ) as event:
            event.job_id = self._progress.id
            finished = self._execute(self._approved, event)
            _record(event, finished)
            self._progress = finished

    def _execute(self, approved: Plan, event: diagnostics.Event) -> Progress:
        self._stage = "lock"
        try:
            with self.cache.lock_import():
                self._stage = "checkpoint"
                self.journal.register_worker()
                try:
                    self._run_transfer(approved)
                finally:
                    cancelled = self.journal.unregister_worker()
                if cancelled:
                    self.journal.clear()
                    return replace(self._progress, state="cancelled", active=0, queued=0)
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

    def _run_transfer(self, approved: Plan) -> None:
        self._stage = "coverage"
        current = self._checked(approved)
        self._progress = replace(
            self._progress,
            remaining=current.missing,
            queued=current.missing,
            written=self._progress.total - current.missing,
        )
        self._stage = "checkpoint"
        if self.journal.cancelling():
            return
        self.journal.begin(approved, self._progress)
        if current.missing:
            self._stage = "binding"
            self.cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
            self._stage = "transfer"
            asyncio.run(self._transfer(current))
            self._stage = "checkpoint"

    def _stopping(self) -> bool:
        return self._pause.is_set() or bool(self._progress.message) or self.journal.cancelling()

    async def _transfer(self, plan: Plan) -> None:
        # Keep a bounded window even when the first response or the disk is slow.
        # Consume in cell order to merge successive years into a single cache write.
        batches = iter(sorted(plan.batches, key=lambda b: b.cells))
        window: deque[tuple[Batch, asyncio.Task[Tile]]] = deque()
        async with AsyncClient(timeout=60, follow_redirects=False) as client:

            def fill() -> None:
                while len(window) < self.concurrency and not self._stopping():
                    batch = next(batches, None)
                    if batch is None:
                        return
                    old = self._progress
                    self._progress = replace(
                        old, state="active", active=old.active + batch.days, queued=old.queued - batch.days
                    )
                    window.append((batch, asyncio.create_task(self._fetch(client, batch))))

            try:
                fill()
                while window:
                    started = perf_counter()
                    waiting = 0.0
                    count = 0
                    cells = window[0][0].cells
                    pending: dict[Location, ArchiveResult] = {}
                    periods: list[Period] = []
                    days = 0
                    while window and window[0][0].cells == cells and len(periods) < _PERIODS_PER_WRITE:
                        batch, task = window.popleft()
                        before = perf_counter()
                        received = await task
                        waiting += perf_counter() - before
                        count += 1
                        days += batch.days
                        if received:
                            periods.append(batch.period)
                            _merge(pending, batch, received)
                        fill()
                    written = await self._commit(pending, tuple(periods), days)
                    if isinstance(self._window, AdaptiveWindow):
                        self._window.published(
                            batches=count, days=written, elapsed=perf_counter() - started, waiting=waiting
                        )
                        fill()
            finally:
                for _, task in window:
                    task.cancel()
                await asyncio.gather(*(task for _, task in window), return_exceptions=True)

    async def _retry(self, delay: float) -> bool:
        await asyncio.sleep(delay)
        if self._stopping():
            return False
        if event := diagnostics.current():
            event.retries += 1
        return True

    async def _fetch(self, client: AsyncClient, batch: Batch) -> Tile:
        locations = tuple(point(key) for key in batch.cells)
        for attempt in range(len(RETRY_DELAYS) + 1):
            if attempt and not await self._retry(RETRY_DELAYS[attempt - 1]):
                return {}
            old = self._progress
            self._progress = replace(old, attempts=old.attempts + 1, retries=old.retries + int(attempt > 0))
            try:
                result = await fetch_grid_tile_async(
                    client, self._archive_endpoint, locations, batch.period, model=IFS_MODEL
                )
            except ArchiveError as exc:
                if isinstance(self._window, AdaptiveWindow) and exc.retryable:
                    self._window.throttled()
                if exc.retryable and attempt < len(RETRY_DELAYS):
                    continue
                if event := diagnostics.current():
                    event.cause = "timeout" if isinstance(exc.__cause__, httpx.TimeoutException) else "archive"
                self._progress = replace(self._progress, message=_archive_message(exc))
                return {}
            if any(r.status != "complete" for r in result.values()):
                if event := diagnostics.current():
                    event.cause = "incomplete_response"
                self._progress = replace(self._progress, message="Some weather fields are missing.")
            return result
        return {}

    async def _commit(self, pending: dict[Location, ArchiveResult], periods: tuple[Period, ...], days: int) -> int:
        self._stage = "publish"
        written = await asyncio.to_thread(self._publish, pending, periods) if pending else 0
        old = self._progress
        self._progress = replace(
            old,
            active=old.active - days,
            written=old.written + written,
            remaining=old.remaining - written,
            failed=old.failed + days - written,
        )
        self._stage = "checkpoint"
        await asyncio.to_thread(self.journal.save, self._progress)
        self._stage = "transfer"
        return written

    def _publish(self, received: dict[Location, ArchiveResult], periods: tuple[Period, ...]) -> int:
        with diagnostics.publication_lock(self.publication):
            for location, result in received.items():
                self.cache.save(location, ENDPOINT, result)
        if any(result.status != "complete" for result in received.values()):
            return preview(
                self.cache, Scope(self.cache.dataset, tuple(p.location_id for p in received), periods)
            ).cached
        return sum(len(result.rows) for result in received.values())


def _merge(pending: dict[Location, ArchiveResult], batch: Batch, received: Tile) -> None:
    for key in batch.cells:
        location = point(key)
        result = received[location.latitude, location.longitude]
        if location in pending:
            old = pending[location]
            result = replace(
                result,
                rows=old.rows | result.rows,
                missing_dates=old.missing_dates + result.missing_dates,
                issues=old.issues + result.issues,
                returned_dates=old.returned_dates + result.returned_dates,
                expected=old.expected + result.expected,
                units=result.units | old.units,
            )
        pending[location] = result
