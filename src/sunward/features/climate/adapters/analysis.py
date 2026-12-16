"""Calculate offline comparisons with DuckDB over the local Parquet cache."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import astuple
from typing import TYPE_CHECKING

import duckdb

from sunward.features.climate.domain import ComparisonRow, Metric

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache
    from sunward.features.climate.domain import Location, Period, Thresholds

METRICS = {
    "sunshine_hours": "sum(sunshine_hours) / 3600",
    "mean_temperature_c": "avg(mean_temperature_c)",
    "mean_low_c": "avg(mean_low_c)",
    "mean_high_c": "avg(mean_high_c)",
    "sunny_days": "sum(sunny_days)",
    "mostly_sunny_days": "sum(mostly_sunny_days)",
    "gloomy_days": "sum(gloomy_days)",
    "wet_days": "sum(wet_days)",
    "pleasant_winter_days": "sum(pleasant_winter_days)",
    "pleasant_general_days": "sum(pleasant_general_days)",
}
RANKINGS = ("sunny-days", "sunshine-hours", "pleasant-winter-days")
_AGGREGATES = ", ".join(f"{aggregate}, count({metric})" for metric, aggregate in METRICS.items())
# Only the fixed metric names and expressions above are interpolated as SQL.
_COMPARE = f"""
WITH settings AS (
    SELECT ? AS sunny_fraction, ? AS mostly_sunny_fraction, ? AS gloomy_seconds, ? AS wet_mm,
           ? AS pleasant_fraction, ? AS pleasant_rain_mm, ? AS winter_min_c, ? AS general_min_c, ? AS general_max_c
), days AS (
    SELECT *, CASE WHEN daylight_duration > 0 THEN sunshine_duration / daylight_duration END AS fraction
    FROM observations WHERE dataset = ? AND date BETWEEN ? AND ?
), daily_metrics AS (
    SELECT
        location_id,
        sunshine_duration AS sunshine_hours,
        temperature_2m_mean AS mean_temperature_c,
        temperature_2m_min AS mean_low_c,
        temperature_2m_max AS mean_high_c,
        (fraction >= sunny_fraction)::INTEGER AS sunny_days,
        (fraction >= mostly_sunny_fraction)::INTEGER AS mostly_sunny_days,
        (sunshine_duration < gloomy_seconds)::INTEGER AS gloomy_days,
        (precipitation_sum >= wet_mm)::INTEGER AS wet_days,
        CASE WHEN fraction IS NOT NULL AND precipitation_sum IS NOT NULL AND temperature_2m_max IS NOT NULL
            THEN (fraction >= pleasant_fraction AND precipitation_sum < pleasant_rain_mm
                  AND temperature_2m_max >= winter_min_c)::INTEGER END AS pleasant_winter_days,
        CASE WHEN fraction IS NOT NULL AND precipitation_sum IS NOT NULL AND temperature_2m_max IS NOT NULL
            THEN (fraction >= pleasant_fraction AND precipitation_sum < pleasant_rain_mm
                  AND temperature_2m_max BETWEEN general_min_c AND general_max_c)::INTEGER END AS pleasant_general_days,
        daylight_duration = 0 AS zero_daylight,
        sunshine_duration IS NULL OR daylight_duration IS NULL OR precipitation_sum IS NULL OR
            temperature_2m_mean IS NULL OR temperature_2m_min IS NULL OR temperature_2m_max IS NULL AS missing_input
    FROM days CROSS JOIN settings
)
SELECT location_id, count(*), count(*) FILTER (WHERE missing_input), count(*) FILTER (WHERE zero_daylight),
       {_AGGREGATES}
FROM daily_metrics GROUP BY location_id
"""  # noqa: S608

_GRID_CELLS = """
SELECT DISTINCT location_id, returned_latitude, returned_longitude FROM observations WHERE dataset = ?
"""


def compare(
    cache: ParquetCache, locations: list[Location], period: Period, thresholds: Thresholds, ranking: str
) -> list[ComparisonRow]:
    """Compare every shortlisted location and rank metrics with complete coverage."""
    groups = {}
    locations_by_cell: dict[tuple[float, float], set[str]] = defaultdict(set)
    cells_by_location: dict[str, list[tuple[float, float]]] = defaultdict(list)
    files = cache.files()
    if files:
        with duckdb.connect() as database:
            database.read_parquet(files).create_view("observations")
            rows = database.execute(
                _COMPARE, [*astuple(thresholds), cache.dataset, period.start, period.end]
            ).fetchall()
            groups = {row[0]: row[1:] for row in rows}
            for location_id, latitude, longitude in database.execute(_GRID_CELLS, [cache.dataset]).fetchall():
                cell = (latitude, longitude)
                locations_by_cell[cell].add(location_id)
                cells_by_location[location_id].append(cell)

    results = []
    for location in locations:
        entry = groups.get(location.location_id)
        cells = sorted(cells_by_location[location.location_id])
        present, missing, zero, *values = entry if entry is not None else (0, 0, 0)
        metrics = (
            {name: Metric(value, valid) for name, value, valid in zip(METRICS, values[::2], values[1::2], strict=True)}
            if entry is not None
            else dict.fromkeys(METRICS, Metric())
        )
        results.append(
            ComparisonRow(
                location,
                metrics,
                period.days - present,
                missing,
                zero,
                cells,
                any(len(locations_by_cell[cell]) > 1 for cell in cells),
            )
        )
    return _rank(results, ranking.replace("-", "_"), period.days)


def _rank(rows: list[ComparisonRow], metric: str, expected: int) -> list[ComparisonRow]:
    eligible = [row for row in rows if row.metrics[metric].valid_days == expected]
    eligible.sort(key=lambda row: row.metrics[metric].value or 0, reverse=True)
    rank = 0
    previous = None
    for index, row in enumerate(eligible, start=1):
        score = row.metrics[metric].value
        if score != previous:
            rank = index
        row.rank = rank
        previous = score
    return eligible + [row for row in rows if row.rank is None]
