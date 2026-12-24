"""Keep independent coordinate evidence separate from predicted grid weather."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

import duckdb

from sunward.features.climate.domain import IFS_MODEL, UNITS, observation
from sunward.features.climate.grid import IfsCell

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache
    from sunward.features.explorer.domain import Town

REVISION = "tuks-ifs-observed-2026-12-17"
ENDPOINT = "https://meteo.tuks.cz/v1/archive"


@dataclass(frozen=True)
class Check:
    """Valid days only, grouped into contiguous ranges at the checked point."""

    returned: tuple[str, ...]
    dates: tuple[tuple[date, date], ...]


def ranges(days: set[date]) -> tuple[tuple[date, date], ...]:
    """Never claim dates across a gap."""
    groups: list[tuple[date, date]] = []
    for day in sorted(days):
        if groups and groups[-1][1] + timedelta(days=1) == day:
            groups[-1] = (groups[-1][0], day)
        else:
            groups.append((day, day))
    return tuple(groups)


def checks(cache: ParquetCache, towns: list[Town]) -> dict[str, Check]:
    """Consider only compatible town ID, coordinates, revision and complete evidence."""
    marker = cache.directory / "town-archive.json"
    if not marker.exists() or json.loads(marker.read_text()) != {
        "model": IFS_MODEL,
        "source": ENDPOINT,
        "archive_revision": REVISION,
    }:
        return {}
    paths = cache.files()
    if not paths:
        return {}
    by_id = {t.id: t for t in towns}
    returned: dict[str, set[str]] = {}
    dates: dict[str, set[date]] = {}
    with duckdb.connect() as db:
        records = db.execute(
            """
        SELECT location_id,requested_latitude,requested_longitude,returned_latitude,returned_longitude,date,units,
        sunshine_duration,daylight_duration,temperature_2m_mean,temperature_2m_min,temperature_2m_max,precipitation_sum
        FROM read_parquet(?) WHERE dataset=? AND source=? AND model=? AND utc_offset_seconds=0
        """,
            [paths, cache.dataset, ENDPOINT, IFS_MODEL],
        ).fetchall()
    for key, lat, lon, y, x, day, units, *values in records:
        town = by_id.get(key)
        if not town or (lat, lon) != (town.latitude, town.longitude):
            continue
        cell = IfsCell.nearest(y, x)
        if not cell.matches_centre(y, x):
            continue
        returned.setdefault(key, set()).add(cell.cell_id)
        metadata = json.loads(units) if units is not None else None
        if (
            isinstance(metadata, dict)
            and UNITS.items() <= metadata.items()
            and all(observation(v) is not None for v in values)
        ):
            dates.setdefault(key, set()).add(day)
    return {key: Check(tuple(sorted(ids)), ranges(dates.get(key, set()))) for key, ids in returned.items()}
