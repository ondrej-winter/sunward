"""Orchestrate the archive workflow independently of HTTP and storage."""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable

    from sunward.features.climate.domain import ArchiveResult, Location, Period


class ArchiveError(Exception):
    """Describe which part of an archive request failed."""

    def __init__(self, message: str, *, status: str, http_status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.http_status = http_status
        self.retryable = retryable


class ImportCache(Protocol):
    """Publish a location's verified archive rows independently of other locations."""

    dataset: str

    def save(self, location: Location, source: str, result: ArchiveResult) -> int:
        """Publish the rows and return the number written."""
        ...

    def disk_bytes(self) -> int:
        """Measure the size of the published data."""
        ...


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
        written += cache.save(location, source, result)
        report.append({"location_id": location.location_id, **archive_summary(result)})
    summary = {
        "dataset": cache.dataset,
        "elapsed_seconds": round(monotonic() - started, 3),
        "rows_written": written,
        "disk_bytes": cache.disk_bytes(),
        "locations": report,
    }
    return summary, all(item["status"] == "complete" for item in report)
