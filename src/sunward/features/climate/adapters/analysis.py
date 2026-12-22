"""Calculate offline comparisons with DuckDB over the local Parquet cache."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import astuple, dataclass
from itertools import batched
from statistics import median, pstdev
from typing import TYPE_CHECKING, TypedDict

import duckdb

from sunward.features.climate.domain import IFS_MODEL, ComparisonRow, Metric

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
HISTORY_LOCATION_BATCH = 512
_AGGREGATES = ", ".join(f"{aggregate}, count({metric})" for metric, aggregate in METRICS.items())
_OBSERVATION_COUNTS = """
count(*) AS present_days, count(*) FILTER (WHERE missing_input) AS missing_input_days,
count(*) FILTER (WHERE zero_daylight) AS zero_daylight_days
"""
# Only the fixed metric names and expressions above are interpolated as SQL.
_DAILY_METRICS = """
WITH settings AS (
    SELECT ? AS sunny_fraction, ? AS mostly_sunny_fraction, ? AS gloomy_seconds, ? AS wet_mm,
           ? AS pleasant_fraction, ? AS pleasant_rain_mm, ? AS winter_min_c, ? AS general_min_c, ? AS general_max_c
), days AS (
    SELECT *, CASE WHEN daylight_duration > 0 THEN sunshine_duration / daylight_duration END AS fraction
    FROM observations WHERE dataset = ? AND date BETWEEN ? AND ?
), daily_metrics AS (
    SELECT
        location_id,
        date AS day,
        source,
        returned_latitude,
        returned_longitude,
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
"""
_COMPARE = f"""
{_DAILY_METRICS}
SELECT location_id, list(DISTINCT source ORDER BY source), {_OBSERVATION_COUNTS}, {_AGGREGATES}
FROM daily_metrics GROUP BY location_id
"""  # noqa: S608

_GRID_CELLS = """
SELECT DISTINCT location_id, returned_latitude, returned_longitude
FROM observations WHERE dataset = ? AND (? OR date BETWEEN ? AND ?)
"""
_PERIOD_TOTALS = ", ".join(
    f"{aggregate} AS {metric}, count({metric}) AS {metric}_days" for metric, aggregate in METRICS.items()
)
_WINDOW_TOTALS = ", ".join(
    f"favg({metric} ORDER BY start_date) FILTER (WHERE {metric}_days = expected_days), "
    f"sum({metric}_days), count(*) FILTER (WHERE {metric}_days = expected_days)"
    for metric in METRICS
)
_WINDOW_SUMMARY = f"""
{_DAILY_METRICS}
, group_periods AS (
    SELECT unnest(?::INTEGER[]) AS group_id, unnest(?::DATE[]) AS start_date,
           unnest(?::DATE[]) AS end_date, unnest(?::INTEGER[]) AS expected_days
), periods AS (
    SELECT DISTINCT start_date, end_date, expected_days FROM group_periods
), period_totals AS (
    SELECT start_date, end_date, expected_days, location_id, list(DISTINCT source) AS sources,
           list(DISTINCT [returned_latitude, returned_longitude]) AS cells, {_OBSERVATION_COUNTS}, {_PERIOD_TOTALS}
           {{daily_flags}}
    FROM daily_metrics JOIN periods ON day BETWEEN start_date AND end_date
    WHERE location_id IN (SELECT unnest(?::VARCHAR[]))
    GROUP BY start_date, end_date, expected_days, location_id
)
SELECT group_id, location_id, list_sort(list_distinct(flatten(list(sources)))),
       list_sort(list_distinct(flatten(list(cells)))),
       sum(present_days), sum(missing_input_days), sum(zero_daylight_days), {{yearly}}, {_WINDOW_TOTALS}
FROM period_totals JOIN group_periods USING (start_date, end_date, expected_days)
GROUP BY group_id, location_id
"""  # noqa: S608


def _window_query(metric: str | None) -> str:
    if metric is None:
        return _WINDOW_SUMMARY.format(daily_flags="", yearly="NULL")
    if metric not in METRICS:
        msg = f"Unknown metric {metric!r}."
        raise ValueError(msg)
    # One ordered string per period. Only complete periods can contribute a run.
    flags = ", string_agg(gloomy_days::VARCHAR, '' ORDER BY day) AS gloomy_flags"
    yearly = f"""
        list(struct_pack(
            season := year(end_date),
            score := CASE WHEN {metric}_days = expected_days THEN {metric} END,
            flags := CASE WHEN gloomy_days_days = expected_days THEN gloomy_flags END
        ) ORDER BY end_date)
    """
    return _WINDOW_SUMMARY.format(daily_flags=flags, yearly=yearly)


@dataclass(frozen=True, slots=True)
class Reliability:
    """Selected metric totals and longest gloomy spells for independently complete periods."""

    totals: dict[int, float]
    streaks: dict[int, int]
    worst: float | None
    worst_years: list[int]
    median: float | None
    stddev: float | None
    longest_streak: int | None


class _AnnualPeriod(TypedDict):
    season: int
    score: float | None
    flags: str | None


def _reliability(periods: list[_AnnualPeriod]) -> Reliability:
    totals = {period["season"]: period["score"] for period in periods if period["score"] is not None}
    streaks = {
        period["season"]: max(map(len, period["flags"].split("0"))) for period in periods if period["flags"] is not None
    }
    worst = min(totals.values(), default=None)
    return Reliability(
        totals,
        streaks,
        worst,
        [year for year, value in totals.items() if value == worst],
        median(totals.values()) if totals else None,
        pstdev(totals.values()) if totals else None,
        max(streaks.values(), default=None),
    )


@dataclass(frozen=True, slots=True)
class HistoryMetric:
    """An average of complete periods and coverage across all periods."""

    value: int | float | None = None
    valid_days: int = 0
    eligible_periods: int = 0

    def status(self, expected_periods: int) -> str:
        """Classify coverage by complete periods for the metric."""
        if not self.eligible_periods:
            return "unavailable"
        return "complete" if self.eligible_periods == expected_periods else "partial"


@dataclass(frozen=True, slots=True)
class WindowMetrics:
    """Period-type averages and provenance for one location and window."""

    metrics: dict[str, HistoryMetric]
    archive_sources: list[str]
    grid_cells: list[tuple[float, ...]]
    present_days: int
    missing_input_days: int
    zero_daylight_days: int
    reliability: Reliability | None


def aggregate_windows(
    cache: ParquetCache,
    groups: list[list[Period]],
    locations: list[Location],
    thresholds: Thresholds,
    reliability_metric: str | None = None,
) -> dict[tuple[int, str], WindowMetrics]:
    """Aggregate complete periods in bounded location batches before returning results to Python."""
    memberships = [(index, period) for index, periods in enumerate(groups) for period in periods]
    if not memberships:
        return {}
    query = _window_query(reliability_metric)
    starts = [period.start for _, period in memberships]
    ends = [period.end for _, period in memberships]
    results = {}
    arguments = [
        *astuple(thresholds),
        cache.dataset,
        min(starts),
        max(ends),
        [index for index, _ in memberships],
        starts,
        ends,
        [period.days for _, period in memberships],
    ]
    with duckdb.connect(config={"threads": 2}) as database:
        for batch in batched(locations, HISTORY_LOCATION_BATCH, strict=False):
            files = cache.location_files(batch)
            if not files:
                continue
            database.read_parquet(files).create_view("observations", replace=True)
            cache.check_requested_coordinates(database, batch)
            cursor = database.execute(query, [*arguments, [location.location_id for location in batch]])
            while rows := cursor.fetchmany(2048):
                for group_id, key, sources, cells, present, missing_input, zero_daylight, yearly, *values in rows:
                    metrics = {
                        name: HistoryMetric(value, days, complete)
                        for name, value, days, complete in zip(
                            METRICS, values[::3], values[1::3], values[2::3], strict=True
                        )
                    }
                    results[group_id, key] = WindowMetrics(
                        metrics,
                        sources,
                        [tuple(cell) for cell in cells],
                        present,
                        missing_input,
                        zero_daylight,
                        _reliability(yearly) if yearly is not None else None,
                    )
    return results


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
            cache.check_requested_coordinates(database, locations)
            rows = database.execute(
                _COMPARE, [*astuple(thresholds), cache.dataset, period.start, period.end]
            ).fetchall()
            groups = {row[0]: row[1:] for row in rows}
            grid_args = [cache.dataset, cache.model != IFS_MODEL, period.start, period.end]
            for location_id, latitude, longitude in database.execute(_GRID_CELLS, grid_args).fetchall():
                cell = (latitude, longitude)
                locations_by_cell[cell].add(location_id)
                cells_by_location[location_id].append(cell)

    results = []
    for location in locations:
        entry = groups.get(location.location_id)
        cells = sorted(cells_by_location[location.location_id])
        sources, present, missing, zero, *values = entry if entry is not None else ([], 0, 0, 0)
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
                sources,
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
