"""Summarize complete calendar months and winters at equal weight."""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.analysis import METRICS, HistoryMetric, WindowMetrics, aggregate_windows
from sunward.features.climate.domain import Period

if TYPE_CHECKING:
    from sunward.features.climate.adapters.analysis import Reliability
    from sunward.features.climate.adapters.cache import ParquetCache
    from sunward.features.climate.domain import Location, Thresholds


@dataclass(slots=True)
class HistoryRow:
    """A location's averages, observed provenance and rank for a period type."""

    location: Location
    metrics: dict[str, HistoryMetric]
    archive_sources: list[str]
    grid_cells: list[tuple[float, ...]]
    present_days: int = 0
    missing_input_days: int = 0
    zero_daylight_days: int = 0
    rank: int | None = None
    reliability: Reliability | None = None


@dataclass(frozen=True)
class HistoryGroup:
    """A comparison within a window for one calendar month or for winter."""

    window: Period
    period_type: str
    expected_periods: int
    expected_days: int
    rows: list[HistoryRow]


def _month(year: int, month: int) -> Period:
    return Period(date(year, month, 1), date(year, month, monthrange(year, month)[1]))


def _periods(window: Period) -> dict[str, list[Period]]:
    years = range(window.start.year, window.end.year + 1)
    return {
        **{f"{month:02}": [_month(year, month) for year in years] for month in range(1, 13)},
        "winter": [
            Period(date(year - 1, 12, 1), _month(year, 2).end)
            for year in range(window.start.year + 1, window.end.year + 1)
        ],
    }


def _summarize(location: Location, measured: WindowMetrics | None) -> HistoryRow:
    if measured is None:
        return HistoryRow(location, dict.fromkeys(METRICS, HistoryMetric()), [], [])
    return HistoryRow(
        location,
        measured.metrics,
        measured.archive_sources,
        measured.grid_cells,
        measured.present_days,
        measured.missing_input_days,
        measured.zero_daylight_days,
        reliability=measured.reliability,
    )


def _rank(rows: list[HistoryRow], metric: str, expected_periods: int) -> list[HistoryRow]:
    eligible = [row for row in rows if row.metrics[metric].status(expected_periods) == "complete"]
    eligible.sort(key=lambda row: row.metrics[metric].value or 0, reverse=True)
    previous = None
    rank = 0
    for index, row in enumerate(eligible, start=1):
        score = row.metrics[metric].value
        if score != previous:
            rank = index
        row.rank = rank
        previous = score
    return eligible + [row for row in rows if row.rank is None]


def calendar_windows(end_year: int, lengths: list[int]) -> list[Period]:
    """Make distinct trailing calendar windows in request order."""
    end = date(end_year, 12, 31)
    if any(not 1 <= length <= end_year for length in lengths):
        msg = "Each --window-years must be positive and start in year 1 or later."
        raise ValueError(msg)
    return [Period(date(end_year - length + 1, 1, 1), end) for length in dict.fromkeys(lengths)]


def compare_history(  # noqa: PLR0913 - keep period selection optional for existing comparison callers
    cache: ParquetCache,
    locations: list[Location],
    windows: list[Period],
    thresholds: Thresholds,
    ranking: str,
    *,
    reliability_period: str | None = None,
) -> list[HistoryGroup]:
    """Rank locations independently within each historical window and period type."""
    metric = ranking.replace("-", "_")
    groups = [
        (window, kind, periods)
        for window in windows
        for kind, periods in _periods(window).items()
        if reliability_period is None or kind == reliability_period
    ]
    measured = aggregate_windows(
        cache,
        [periods for _, _, periods in groups],
        locations,
        thresholds,
        reliability_metric=metric if reliability_period else None,
    )
    return [
        HistoryGroup(
            window,
            kind,
            len(periods),
            sum(period.days for period in periods),
            _rank(
                [_summarize(location, measured.get((index, location.location_id))) for location in locations],
                metric,
                len(periods),
            ),
        )
        for index, (window, kind, periods) in enumerate(groups)
    ]
