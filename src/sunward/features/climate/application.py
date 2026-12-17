"""Orchestrate the archive workflow independently of HTTP and storage."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import batched
from time import monotonic
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable

    from sunward.features.climate.domain import ArchiveResult, Location, Period

GRID_TILE_CELLS = 20


class ArchiveError(Exception):
    """Describe which part of an archive request failed."""

    def __init__(self, message: str, *, status: str, http_status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.http_status = http_status
        self.retryable = retryable


class CacheProvenanceConflictError(Exception):
    """Signal that an overlapping response cannot update the published location."""


class ImportCache(Protocol):
    """Publish a location's verified archive rows independently of other locations."""

    dataset: str

    def save(self, location: Location, source: str, result: ArchiveResult) -> int:
        """Publish the rows and return the number written."""
        ...

    def disk_bytes(self) -> int:
        """Measure the size of the published data."""
        ...


class GridImportCache(ImportCache, Protocol):
    """Query complete cell observations before resuming a grid import."""

    def complete_locations(self, locations: list[Location], period: Period) -> set[str]:
        """Find cells with complete coverage for the requested period."""
        ...


@dataclass(frozen=True)
class GridImportProgress:
    """Count cached cells and the results of finished grid tiles."""

    expected_cells: int
    cached_cells: int
    complete_cells: int
    retry_cells: int
    finished_tiles: int
    expected_tiles: int


def archive_summary(result: ArchiveResult) -> dict[str, object]:
    """Describe the coverage and contract issues of a response."""
    return {
        "status": result.status,
        "coverage": result.coverage(),
        "missing_dates": [day.isoformat() for day in result.missing_dates],
        "issues": result.issues,
    }


def import_archives(
    cache: ImportCache,
    locations: list[Location],
    period: Period,
    fetch: Callable[[Location, Period], ArchiveResult],
    source: str,
) -> tuple[dict[str, object], bool]:
    """Persist each usable response and report failures for the requested period."""
    started = monotonic()
    report: list[dict[str, object]] = []
    written = 0
    for location in locations:
        try:
            result = fetch(location, period)
        except ArchiveError as exc:
            report.append(
                {
                    "location_id": location.location_id,
                    "status": exc.status,
                    "missing_days": period.days,
                    "http_status": exc.http_status,
                    "reason": str(exc),
                }
            )
            continue
        count, entry = _save_result(cache, location, source, result)
        written += count
        report.append(entry)
    summary = {
        "dataset": cache.dataset,
        "elapsed_seconds": round(monotonic() - started, 3),
        "rows_written": written,
        "disk_bytes": cache.disk_bytes(),
        "locations": report,
    }
    return summary, all(item["status"] == "complete" for item in report)


def _save_result(
    cache: ImportCache, location: Location, source: str, result: ArchiveResult
) -> tuple[int, dict[str, object]]:
    entry = {"location_id": location.location_id, **archive_summary(result)}
    try:
        return cache.save(location, source, result), entry
    except CacheProvenanceConflictError as exc:
        entry.update(status="provenance_conflict", reason=str(exc))
        return 0, entry


def import_grid(  # noqa: PLR0913 - progress is an optional presentation callback
    cache: GridImportCache,
    cells: list[Location],
    period: Period,
    fetch: Callable[[tuple[Location, ...], Period], dict[tuple[float, float], ArchiveResult]],
    source: str,
    *,
    progress: Callable[[GridImportProgress], None] | None = None,
) -> tuple[dict[str, object], bool]:
    """Import bounded native grid batches, retrying incomplete cells on the next run."""
    started = monotonic()
    complete = cache.complete_locations(cells, period)
    remaining = [cell for cell in cells if cell.location_id not in complete]
    tiles: list[dict[str, object]] = []
    written = 0
    skipped = len(complete)
    attempted_cells = 0
    expected_tiles = (len(remaining) + GRID_TILE_CELLS - 1) // GRID_TILE_CELLS
    if progress is not None:
        progress(GridImportProgress(len(cells), skipped, skipped, 0, 0, expected_tiles))
    for tile in batched(remaining, GRID_TILE_CELLS, strict=False):
        tile_ids = [cell.location_id for cell in tile]
        try:
            results = fetch(tile, period)
        except ArchiveError as exc:
            tiles.append({"cells": tile_ids, "status": exc.status, "http_status": exc.http_status, "reason": str(exc)})
        else:
            entries = []
            for cell in tile:
                count, entry = _save_result(cache, cell, source, results[cell.latitude, cell.longitude])
                written += count
                entries.append(entry)
                if entry["status"] == "complete":
                    complete.add(cell.location_id)
            status = "complete" if all(entry["status"] == "complete" for entry in entries) else "incomplete"
            tiles.append({"cells": tile_ids, "status": status, "locations": entries})
        attempted_cells += len(tile)
        if progress is not None:
            progress(
                GridImportProgress(
                    len(cells),
                    skipped,
                    len(complete),
                    skipped + attempted_cells - len(complete),
                    len(tiles),
                    expected_tiles,
                )
            )
    return {
        "dataset": cache.dataset,
        "source": source,
        "start_date": period.start.isoformat(),
        "end_date": period.end.isoformat(),
        "elapsed_seconds": round(monotonic() - started, 3),
        "rows_written": written,
        "disk_bytes": cache.disk_bytes(),
        "skipped_cells": skipped,
        "complete_cells": len(complete),
        "expected_cells": len(cells),
        "tiles": tiles,
    }, len(complete) == len(cells)
