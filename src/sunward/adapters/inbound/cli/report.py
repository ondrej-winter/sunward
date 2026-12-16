"""Render the same climate comparison as console tables and CSV."""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.analysis import METRICS

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from sunward.features.climate.domain import ComparisonRow, Period, Thresholds

SUNSHINE_BASIS = "ERA5 model estimate"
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


def render_report(report: ComparisonReport, export: Path | None) -> None:
    """Write the report and optionally export the same values to CSV."""
    period, dataset, ranking = report.period, report.dataset, report.ranking
    settings = asdict(report.thresholds)
    heading = f"{dataset} | {period.start} through {period.end} UTC | Rank by {ranking} | {SUNSHINE_BASIS}"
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
                ref,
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
            "sunshine_basis": SUNSHINE_BASIS,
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
            "Ref",
            "ERA5 grid",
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
        with export.open("w", encoding="utf-8", newline="") as file:
            csv_output = csv.DictWriter(file, fieldnames=list(records[0]))
            csv_output.writeheader()
            csv_output.writerows(records)
