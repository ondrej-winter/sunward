"""Render the same climate comparison as console tables and CSV."""

from __future__ import annotations

import csv
import json
import sys
from calendar import month_name
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import chain
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.analysis import METRICS
from sunward.features.climate.domain import IFS_MODEL, MODEL

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence
    from pathlib import Path

    from sunward.features.climate.adapters.history import HistoryGroup, HistoryRow
    from sunward.features.climate.domain import ComparisonRow, Period, Thresholds

MODEL_NAMES = {MODEL: "ERA5", IFS_MODEL: "ECMWF IFS"}
METRIC_LABELS = {
    "sunshine_hours": "Sunshine (hours)",
    "mean_temperature_c": "Mean temperature (°C)",
    "mean_low_c": "Mean daily low (°C)",
    "mean_high_c": "Mean daily high (°C)",
    "sunny_days": "Sunny days",
    "mostly_sunny_days": "Mostly sunny days",
    "gloomy_days": "Gloomy days",
    "wet_days": "Wet days",
    "pleasant_winter_days": "Pleasant winter days",
    "pleasant_general_days": "Pleasant general days",
}


def _table(headers: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> str:
    widths = [max(map(len, column)) for column in zip(headers, *rows, strict=True)]
    return "\n".join(
        "  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)).rstrip()
        for row in [headers, *rows]
    )


def _display(value: float | None) -> str:
    return "" if value is None else format(value, ".8g")


@dataclass(frozen=True)
class ComparisonReport:
    """The comparison rows and the metadata needed to interpret them."""

    rows: list[ComparisonRow]
    dataset: str
    period: Period
    thresholds: Thresholds
    ranking: str
    model: str
    archive_revision: str


def render_report(report: ComparisonReport, export: Path | None) -> None:
    """Write the report and optionally export the same values to CSV."""
    period, dataset, ranking = report.period, report.dataset, report.ranking
    settings = asdict(report.thresholds)
    model = MODEL_NAMES[report.model]
    sunshine_basis = f"{model} model estimate"
    heading = f"{dataset} | {period.start} through {period.end} UTC | Rank by {ranking} | {sunshine_basis}"
    thresholds = "Thresholds  " + ", ".join(f"{name}={value:g}" for name, value in settings.items())
    overview = []
    table_rows = []
    records = []
    ranking_metric = ranking.replace("-", "_")
    for row in report.rows:
        location = row.location
        ref = "yes" if location.location_id == "sanremo" else "no"
        rank = str(row.rank) if row.rank is not None else ""
        exclusion = "" if rank else (f"Ranking coverage {row.metrics[ranking_metric].valid_days}/{period.days}")
        grid = "; ".join(f"{latitude:g},{longitude:g}" for latitude, longitude in row.grid_cells)
        shared = "yes" if row.shared_grid else "no"
        overview.append(
            (
                rank or "—",
                location.name,
                location.location_id,
                ref,
                f"{location.latitude},{location.longitude}",
                grid or "—",
                shared,
                str(row.missing_days),
                str(row.missing_input_days),
                str(row.zero_daylight_days),
                exclusion,
            )
        )
        record = {
            "dataset": dataset,
            "start_date": period.start,
            "end_date": period.end,
            "ranking": ranking,
            "sunshine_basis": sunshine_basis,
            **settings,
            "location_id": location.location_id,
            "name": location.name,
            "reference": ref,
            "rank": rank,
            "ranking_exclusion": exclusion,
            "requested_latitude": location.latitude,
            "requested_longitude": location.longitude,
            "returned_grid_cells": json.dumps(row.grid_cells),
            "shared_grid": shared,
            "missing_days": row.missing_days,
            "missing_input_days": row.missing_input_days,
            "zero_daylight_days": row.zero_daylight_days,
            "expected_days": period.days,
        }
        if report.model == IFS_MODEL:
            record.update(
                model=report.model,
                archive_sources=json.dumps(row.archive_sources),
                archive_revision=report.archive_revision,
            )
        for name in METRICS:
            metric = row.metrics[name]
            value = _display(metric.value)
            status = metric.status(period.days)
            table_rows.append(
                (location.name, METRIC_LABELS[name], value or "—", f"{metric.valid_days}/{period.days}", status)
            )
            record.update({name: value, f"{name}_valid_days": metric.valid_days, f"{name}_status": status})
        records.append(record)
    locations = _table(
        (
            "Rank",
            "Location",
            "ID",
            "Ref",
            "Requested",
            f"{model} grid",
            "Shared",
            "Missing dates",
            "Missing inputs",
            "Zero daylight",
            "Ranking exclusion",
        ),
        overview,
    )
    measurements = _table(("Location", "Metric", "Value", "Valid/expected", "Status"), table_rows)
    sys.stdout.write(f"{heading}\n{thresholds}\n\n{locations}\n\n{measurements}\n")
    if export is not None:
        _write_csv(export, records)


@dataclass(frozen=True)
class HistoryReport:
    """Historical rows and their comparison settings."""

    groups: list[HistoryGroup]
    dataset: str
    thresholds: Thresholds
    ranking: str
    reference_id: str
    archive_revision: str
    model: str
    reliability: bool = False


_RELIABILITY_HEADERS = ("Worst", "Worst years", "Median", "Std dev", "Longest gloomy run (days)", "Streak periods")


def _reliability_summary(row: HistoryRow, expected: int) -> tuple[str, ...]:
    stats = row.reliability
    if stats is None:
        return ("—", "—", "—", "—", "—", f"0/{expected}")
    return (
        _display(stats.worst) or "—",
        ", ".join(map(str, stats.worst_years)) or "—",
        _display(stats.median) or "—",
        _display(stats.stddev) or "—",
        _display(stats.longest_streak) or "—",
        f"{len(stats.streaks)}/{expected}",
    )


def _reliability_record(row: HistoryRow) -> dict[str, object]:
    stats = row.reliability
    return {
        "worst": _display(stats.worst) if stats else "",
        "worst_years": json.dumps(stats.worst_years if stats else []),
        "median": _display(stats.median) if stats else "",
        "population_stddev": _display(stats.stddev) if stats else "",
        "yearly_totals": json.dumps(stats.totals if stats else {}),
        "longest_gloomy_streak_days": stats.longest_streak if stats else None,
        "streak_eligible_periods": len(stats.streaks) if stats else 0,
        "yearly_gloomy_streak_days": json.dumps(stats.streaks if stats else {}),
    }


def render_history_report(report: HistoryReport, export: Path | None) -> None:
    """Show the selected ranking and export every historical metric."""
    settings = asdict(report.thresholds)
    metric = report.ranking.replace("-", "_")
    model = MODEL_NAMES[report.model]
    sys.stdout.write(
        f"{report.dataset} | Rank by {report.ranking} | {model} model estimate\n"
        f"{model} values represent grid cells. Nearby towns may share the same estimate.\n"
        "Thresholds  " + ", ".join(f"{key}={value:g}" for key, value in settings.items()) + "\n"
    )
    overview = [
        _history_summary(group, row, metric, report.reference_id)
        + (_reliability_summary(row, group.expected_periods) if report.reliability else ())
        for group in report.groups
        for row in group.rows
    ]
    sys.stdout.write(
        _table(
            (
                "Window",
                "Period",
                "Rank",
                "Location",
                "Ref",
                METRIC_LABELS[metric],
                "Valid days",
                "Complete periods",
                "Status",
                "Missing dates",
                "Missing inputs",
                "Zero daylight",
                *(_RELIABILITY_HEADERS if report.reliability else ()),
            ),
            overview,
        )
        + "\n"
    )
    if export is not None:
        _write_csv(export, _history_records(report, metric))


def _history_summary(group: HistoryGroup, row: HistoryRow, metric: str, reference_id: str) -> tuple[str, ...]:
    measurement = row.metrics[metric]
    period = "Winter (DJF)" if group.period_type == "winter" else month_name[int(group.period_type)]
    return (
        f"{group.window.start.year}-{group.window.end.year}",
        period,
        str(row.rank) if row.rank is not None else "—",
        row.location.name,
        "yes" if row.location.location_id == reference_id else "",
        _display(measurement.value) or "—",
        f"{measurement.valid_days}/{group.expected_days}",
        f"{measurement.eligible_periods}/{group.expected_periods}",
        measurement.status(group.expected_periods),
        str(group.expected_days - row.present_days),
        str(row.missing_input_days),
        str(row.zero_daylight_days),
    )


def _history_records(report: HistoryReport, metric: str) -> Iterator[dict[str, object]]:
    settings = asdict(report.thresholds)
    for group in report.groups:
        shared_cells = Counter(cell for row in group.rows for cell in row.grid_cells)
        for row in group.rows:
            location = row.location
            criteria = row.metrics[metric]
            exclusion = f"Complete periods {criteria.eligible_periods}/{group.expected_periods} for {report.ranking}"
            identity = {
                "dataset": report.dataset,
                "window_start": group.window.start,
                "window_end": group.window.end,
                "window_years": group.window.end.year - group.window.start.year + 1,
                "period": group.period_type,
                "location_id": location.location_id,
                "name": location.name,
                "reference": "yes" if location.location_id == report.reference_id else "no",
                "model": report.model,
                "archive_sources": json.dumps(row.archive_sources),
                "archive_revision": report.archive_revision,
                "sunshine_basis": f"{MODEL_NAMES[report.model]} model estimate",
                "requested_latitude": location.latitude,
                "requested_longitude": location.longitude,
                "returned_grid_cells": json.dumps(row.grid_cells),
                "shared_grid": "yes" if any(shared_cells[cell] > 1 for cell in row.grid_cells) else "no",
                "ranking": report.ranking,
                **settings,
            }
            for name, measurement in row.metrics.items():
                if report.reliability and name != metric:
                    continue
                yield {
                    **identity,
                    "metric": name,
                    "value": _display(measurement.value),
                    "valid_days": measurement.valid_days,
                    "expected_days": group.expected_days,
                    "eligible_periods": measurement.eligible_periods,
                    "expected_periods": group.expected_periods,
                    "status": measurement.status(group.expected_periods),
                    "rank": row.rank if name == metric else "",
                    "ranking_exclusion": exclusion if name == metric and row.rank is None else "",
                    "missing_days": group.expected_days - row.present_days,
                    "missing_input_days": row.missing_input_days,
                    "zero_daylight_days": row.zero_daylight_days,
                    **(_reliability_record(row) if report.reliability else {}),
                }


def _write_csv(export: Path, records: Iterable[dict[str, object]]) -> None:
    remaining = iter(records)
    first = next(remaining)
    with export.open("w", encoding="utf-8", newline="") as file:
        csv_output = csv.DictWriter(file, fieldnames=list(first))
        csv_output.writeheader()
        csv_output.writerows(chain((first,), remaining))
