"""Plan missing UTC cell-days with the same provenance checks as cached analysis."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import batched
from typing import TYPE_CHECKING

import duckdb

from sunward.features.climate.application import GRID_TILE_CELLS
from sunward.features.climate.domain import IFS_MODEL, UNITS, Location, Period
from sunward.features.climate.grid import IFS_GRID, IfsCell
from sunward.features.explorer.adapters.checks import ENDPOINT, REVISION, ranges

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sunward.features.climate.adapters.cache import ParquetCache

_GRID = {"source": ENDPOINT, "grid": IFS_GRID, "archive_revision": REVISION}
MONTH_DAYS = 31
_TILE_LENGTH = timedelta(days=366)
_SCAN_SIZE = 512
_COMPLETE = " AND ".join(f"{key} IS NOT NULL" for key in UNITS)


@dataclass(frozen=True)
class Scope:
    """Immutable original scope, independent of later viewport and query changes."""

    dataset: str
    cells: tuple[str, ...]
    periods: tuple[Period, ...]
    town: str = ""
    reference: str = ""
    source: str = ENDPOINT
    revision: str = REVISION
    grid: str = IFS_GRID
    model: str = IFS_MODEL
    target: str = ""


@dataclass(frozen=True, slots=True)
class Batch:
    """A contiguous gap common to at most twenty cells."""

    cells: tuple[str, ...]
    period: Period

    @property
    def days(self) -> int:
        """Count unique requested cell-days."""
        return len(self.cells) * self.period.days


@dataclass(frozen=True)
class Plan:
    """Bind the preview to the actual requested dates and points."""

    scope: Scope
    cached: int
    missing: int
    batches: tuple[Batch, ...]

    def automatic(self) -> bool:
        """P4 covers one measured request shape on deliberate town open only."""
        cost = self.summary()
        if not self.scope.town or not cost["bytes"] or not cost["seconds"] or len(self.batches) != 1:
            return False
        periods = self.scope.periods
        months = {(d.year, d.month) for period in periods for d in (period.start, period.end)}
        return len(months) == 1 and self.batches[0].cells == (self.scope.target,)

    def summary(self) -> dict[str, object]:
        """Do not extrapolate annual measurements to unknown payload shapes."""
        requests = len(self.batches)
        known = all(b.period.days <= MONTH_DAYS for b in self.batches)
        return {
            "cells": len(set(self.scope.cells)),
            "periods": self.scope.periods,
            "town": self.scope.town,
            "reference": self.scope.reference,
            "dataset": self.scope.dataset,
            "revision": self.scope.revision,
            "source": self.scope.source,
            "cached": self.cached,
            "missing": self.missing,
            "requests": requests,
            "bytes": [self.missing * 45, self.missing * 100 + requests * 1000] if known else None,
            "seconds": [requests * 0.1, requests * 2.5] if known else None,
        }


def binding(cache: ParquetCache) -> None:
    """Accept an empty dataset without creating a marker or lock."""
    marker = cache.directory / "grid-archive.json"
    if marker.is_file():
        if json.loads(marker.read_text()) != _GRID or cache.model != IFS_MODEL:
            msg = "This weather source or revision differs from the December study. Its coverage is separate."
            raise ValueError(msg)
    elif cache.files() or (cache.directory / "town-archive.json").exists() or (cache.directory / "model.txt").exists():
        msg = "Missing grid binding. Select a compatible IFS dataset."
        raise ValueError(msg)


def point(key: str) -> Location:
    """Resolve a validated native centre for both preview and execution."""
    cell = IfsCell.from_id(key)
    if IfsCell.nearest(*cell.centre) != cell:
        msg = "Invalid IFS cell identity."
        raise ValueError(msg)
    return Location(key, key, *cell.centre)


def load_checked(
    db: duckdb.DuckDBPyConnection, cache: ParquetCache, locations: Sequence[Location], paths: list[str]
) -> None:
    """Refuse mixed cache files or ambiguous days before reporting coverage."""
    db.read_parquet(paths, filename=True).create_view("observations", replace=True)
    cache.check_requested_coordinates(db, locations)
    meta = db.execute("""
        SELECT filename,location_id,dataset,source,model,utc_offset_seconds,returned_latitude,returned_longitude,units,
               count(*),count(DISTINCT date),count(sunshine_duration),count(daylight_duration),
               count(temperature_2m_mean), count(temperature_2m_min),count(temperature_2m_max),count(precipitation_sum),
               count(*) FILTER (WHERE NOT isfinite(sunshine_duration) OR NOT isfinite(daylight_duration)
                   OR NOT isfinite(temperature_2m_mean) OR NOT isfinite(temperature_2m_min)
                   OR NOT isfinite(temperature_2m_max) OR NOT isfinite(precipitation_sum))
        FROM observations GROUP BY ALL
    """).fetchall()
    seen = set()
    files = dict(zip(paths, [p.location_id for p in locations if cache.location_files([p])], strict=True))
    for filename, key, dataset, source, model, offset, lat, lon, raw, count, distinct, *counts, invalid in meta:
        if (key, dataset, source, model, offset) != (files[filename], cache.dataset, ENDPOINT, IFS_MODEL, 0):
            msg = "Cached source, model, UTC basis, dataset or location conflicts with the selected archive."
            raise ValueError(msg)
        if (
            count != distinct
            or not IfsCell.nearest(lat, lon).matches_centre(lat, lon)
            or IfsCell.nearest(lat, lon).cell_id != key
        ):
            msg = "Cached cell or UTC date identity is inconsistent."
            raise ValueError(msg)
        if invalid:
            msg = "Cached weather contains non-finite observations."
            raise ValueError(msg)
        units = json.loads(raw) if raw is not None else None
        if not isinstance(units, dict) or any(
            n and units.get(k) != v for (k, v), n in zip(UNITS.items(), counts, strict=True)
        ):
            msg = "Cached weather units are incompatible."
            raise ValueError(msg)
        seen.add(key)
    # Compatible unit dictionaries can differ by field order or optional
    # metadata. Validate dates across those groups once for the whole batch.
    if (
        len(seen) < len(meta)
        and db.execute(
            "SELECT 1 FROM observations GROUP BY location_id HAVING count(*) != count(DISTINCT date) LIMIT 1"
        ).fetchone()
    ):
        msg = "Repeated dates in weather data."
        raise ValueError(msg)


def _missing(cache: ParquetCache, keys: tuple[str, ...], days: set[date]) -> dict[Period, list[str]]:
    groups: dict[Period, list[str]] = defaultdict(list)
    all_gaps = ranges(days)
    # Anchor the CLI's 366-day tile limit to the requested dates. The same
    # cut points still apply if a partial response shortens a gap on resume.
    cuts = [
        start + step * _TILE_LENGTH for start, end in all_gaps for step in range(1, (end - start) // _TILE_LENGTH + 1)
    ]
    with duckdb.connect(config={"threads": 2}) as db:
        for chunk in batched(keys, _SCAN_SIZE, strict=False):
            locations = [point(key) for key in chunk]
            paths = cache.location_files(locations)
            complete = {}
            if paths:
                load_checked(db, cache, locations, paths)
                rows = db.execute(
                    f"SELECT location_id,list(date) FROM observations WHERE {_COMPLETE} "  # noqa: S608 - fixed fields
                    "AND date IN (SELECT unnest(?::DATE[])) GROUP BY location_id",
                    [list(days)],
                ).fetchall()
                complete = dict(rows)
            for key in chunk:
                gaps = ranges(days.difference(complete[key])) if key in complete else all_gaps
                for start, end in gaps:
                    first = start
                    for cut in cuts:
                        if first < cut <= end:
                            groups[Period(first, cut - timedelta(days=1))].append(key)
                            first = cut
                    groups[Period(first, end)].append(key)
    return groups


def preview(cache: ParquetCache, scope: Scope) -> Plan:
    """Deduplicate overlapping windows, shared towns and the reference before grouping."""
    if (scope.dataset, scope.source, scope.model, scope.grid, scope.revision) != (
        cache.dataset,
        ENDPOINT,
        IFS_MODEL,
        IFS_GRID,
        REVISION,
    ):
        msg = "The download scope belongs to another dataset or revision."
        raise ValueError(msg)
    binding(cache)
    keys = tuple(sorted(set(scope.cells)))
    days = {day for p in scope.periods for day in p.dates()}
    groups = _missing(cache, keys, days)
    batches = tuple(
        Batch(ids, p)
        for p in sorted(groups, key=lambda p: (p.start, p.end))
        for ids in batched(groups[p], GRID_TILE_CELLS, strict=False)
    )
    missing = sum(batch.days for batch in batches)
    return Plan(scope, len(keys) * len(days) - missing, missing, batches)
