"""Register the Sunward climate workflow and present its results."""

from __future__ import annotations

import json
import sys
from calendar import monthrange
from dataclasses import asdict
from datetime import date
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from sunward.adapters.inbound.cli.report import ComparisonReport, render_report
from sunward.features.climate.adapters.analysis import RANKINGS, compare
from sunward.features.climate.adapters.archive import endpoint_url, fetch_archive, fetch_with_retries
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.application import ArchiveError, archive_summary, import_archives
from sunward.features.climate.domain import SANREMO, Period, Thresholds, parse_date

if TYPE_CHECKING:
    import argparse


def configure_commands(parser: argparse.ArgumentParser) -> None:
    """Install commands for archive diagnostics and the offline workflow."""
    commands = parser.add_subparsers()
    diagnostic = commands.add_parser("diagnose", help="Check the Sanremo daily ERA5 archive response.")
    diagnostic.add_argument("--start", type=parse_date, default=date(2025, 12, 29))
    diagnostic.add_argument("--end", type=parse_date, default=date(2025, 12, 31))
    diagnostic.set_defaults(run=_diagnose)

    importer = commands.add_parser("import", help="Import a CSV shortlist into the local ERA5 Parquet cache.")
    _shortlist_arguments(importer)
    importer.add_argument("--start", type=parse_date, required=True)
    importer.add_argument("--end", type=parse_date, required=True)
    importer.set_defaults(run=_import)

    comparison = commands.add_parser("compare", help="Compare and optionally export cached daily metrics.")
    _shortlist_arguments(comparison)
    period = comparison.add_mutually_exclusive_group(required=True)
    period.add_argument("--year", type=int)
    period.add_argument("--month", metavar="YYYY-MM")
    period.add_argument("--start", type=parse_date)
    comparison.add_argument("--end", type=parse_date)
    comparison.add_argument("--rank-by", choices=RANKINGS, default="sunny-days")
    comparison.add_argument("--csv", type=Path, help="Write this comparison to CSV.")
    for name, value in asdict(Thresholds()).items():
        comparison.add_argument(f"--{name.replace('_', '-')}", type=float, default=value)
    comparison.set_defaults(run=_compare)


def _shortlist_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("shortlist", type=Path, help="Shortlist CSV.")
    parser.add_argument("--dataset", default="pilot", help="Cache dataset ID.")
    parser.add_argument("--cache-dir", type=Path, default=Path(".sunward-cache"), help="Local Parquet cache directory.")


def _diagnose(args: argparse.Namespace) -> int:
    period = Period(args.start, args.end)
    endpoint = endpoint_url()
    report: dict[str, object] = {
        "endpoint": str(endpoint),
        "requested_coordinates": [SANREMO.latitude, SANREMO.longitude],
        "requested_dates": [period.start.isoformat(), period.end.isoformat()],
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
            result = fetch_archive(client, endpoint, SANREMO, period)
    except ArchiveError as exc:
        report.update(
            status=exc.status, reachable=exc.http_status is not None, http_status=exc.http_status, reason=str(exc)
        )
        _write_json(report)
        return 1
    report.update(
        reachable=True,
        returned_coordinates=result.coordinates,
        utc_offset_seconds=0,
        dates=result.returned_dates,
        units=result.units,
        **archive_summary(result),
    )
    _write_json(report)
    return int(result.status != "complete")


def _import(args: argparse.Namespace) -> int:
    period = Period(args.start, args.end)
    locations = read_shortlist(args.shortlist)
    endpoint = endpoint_url()
    cache = ParquetCache(args.cache_dir, args.dataset)
    with httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
        fetch = partial(fetch_with_retries, client, endpoint)
        summary, complete = import_archives(cache, locations, period, fetch, str(endpoint))
    _write_json(summary)
    return int(not complete)


def _comparison_period(args: argparse.Namespace) -> Period:
    if args.start is not None and args.end is not None:
        return Period(args.start, args.end)
    if args.start is not None or args.end is not None:
        msg = "Use --start and --end together for a custom period."
        raise ValueError(msg)
    if args.year is not None:
        return Period(date(args.year, 1, 1), date(args.year, 12, 31))
    start = parse_date(f"{args.month}-01")
    return Period(start, start.replace(day=monthrange(start.year, start.month)[1]))


def _compare(args: argparse.Namespace) -> int:
    period = _comparison_period(args)
    locations = read_shortlist(args.shortlist)
    cache = ParquetCache(args.cache_dir, args.dataset)
    thresholds = Thresholds(**{name: getattr(args, name) for name in asdict(Thresholds())})
    rows = compare(cache, locations, period, thresholds, args.rank_by)
    render_report(ComparisonReport(rows, cache.dataset, period, thresholds, args.rank_by), args.csv)
    return 0


def _write_json(report: object) -> None:
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
