"""Read the pinned discovery study through the existing climate adapters."""

from __future__ import annotations

import csv
import json
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.history import calendar_windows, compare_history
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import Thresholds
from sunward.features.climate.grid import IFS_GRID
from sunward.features.explorer.application import CellResult, Results, Town

if TYPE_CHECKING:
    from pathlib import Path

    from sunward.features.climate.adapters.cache import ParquetCache

REVISION = "tuks-ifs-observed-2026-12-17"
ENDPOINT = "https://meteo.tuks.cz/v1/archive"


class DecemberStudy:
    """Resolve the December catalogue and validated grid binding."""

    def __init__(self, cache: ParquetCache, root: Path) -> None:
        self.cache = cache
        self.cells = root / "cells.csv"
        self.towns = root / "evidence.csv"
        self.marker = cache.directory / "grid-archive.json"

    def generation(self) -> tuple[int, ...]:
        """Track atomic publishes by directory timestamp and the source files."""
        files = self.cache.directory, self.cells, self.towns, self.marker
        if not all(path.exists() for path in files):
            msg = "Missing the December grid or town catalogue. Check the cache directory and dataset."
            raise ValueError(msg)
        if json.loads(self.marker.read_text()) != {"source": ENDPOINT, "grid": IFS_GRID, "archive_revision": REVISION}:
            msg = "This weather source or revision differs from the December study. Its coverage is separate."
            raise ValueError(msg)
        return tuple(path.stat().st_mtime_ns for path in files)

    def read(self) -> dict[int, Results]:
        """Read both windows once, retaining a compact summary per cell."""
        with self.towns.open(encoding="utf-8", newline="") as stream:
            towns = [
                Town(
                    r["location_id"],
                    r["name"],
                    r["country_code"],
                    r["cell_id"],
                    float(r["latitude"]),
                    float(r["longitude"]),
                )
                for r in csv.DictReader(stream)
                if r["status"] == "matched"
            ]
        towns.sort(key=lambda t: (t.name.casefold(), t.id))
        groups = compare_history(
            self.cache,
            read_shortlist(self.cells),
            calendar_windows(2025, [9, 5]),
            Thresholds(),
            "pleasant-winter-days",
            reliability_period="12",
        )
        windows = {}
        for group in groups:
            cells = {}
            for row in group.rows:
                metric = row.metrics["pleasant_winter_days"]
                cells[row.location.location_id] = CellResult(
                    metric.value, row.rank, metric.valid_days, metric.eligible_periods, row.zero_daylight_days
                )
            if set(cells) != {town.cell for town in towns}:
                msg = "Town evidence and grid catalogue disagree. Restore the matching study files."
                raise ValueError(msg)
            windows[group.expected_periods] = Results(towns, cells, sum(c.rank is not None for c in cells.values()))
        return windows
