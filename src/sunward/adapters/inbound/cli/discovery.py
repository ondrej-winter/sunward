"""Build the European catalogue and preview or run weather downloads."""

from __future__ import annotations

import json
import sys
from argparse import ArgumentTypeError
from collections import deque
from math import ceil
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING, cast

import duckdb

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import IFS_START, parse_date
from sunward.features.explorer.adapters.catalogue import evidence_rows, manifest
from sunward.features.explorer.adapters.europe import DATASET, build, refresh
from sunward.features.explorer.adapters.gaps import preview
from sunward.features.explorer.adapters.jobs import Jobs, cancel_download
from sunward.features.explorer.domain.calendar import last_day
from sunward.features.explorer.domain.concurrency import DEFAULT_CONCURRENCY, MAX_CONCURRENCY, Concurrency
from sunward.features.explorer.domain.downloads import ENDPOINT, INTERNAL_ENDPOINT, Scope

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

    from sunward.features.climate.domain import Period
    from sunward.features.explorer.domain.downloads import Plan
    from sunward.features.runtime_configuration.application.dtos import AppSettings

_PROGRESS_SECONDS = 5
_RATE_SAMPLES = 1 + 60 // _PROGRESS_SECONDS


def _cache(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--cache-dir", dest="cache", metavar="DIR", help="Catalogue and weather root.")


def _raw_directory(value: str) -> Path:
    directory = value.strip()
    if not directory or "\x00" in directory:
        msg = "Expected a GeoNames directory."
        raise ArgumentTypeError(msg)
    return Path(directory)


def geonames_arguments(parser: argparse.ArgumentParser) -> None:
    """Accept an explicit offline source for this command only."""
    parser.add_argument(
        "--geonames",
        type=_raw_directory,
        metavar="DIR",
        help="Use local allCountries.zip and countryInfo.txt (legacy cities500.zip also supported).",
    )
    parser.add_argument("--catalogue-date", type=parse_date, help="Local snapshot date (YYYY-MM-DD).")


def catalogue_arguments(parser: argparse.ArgumentParser) -> None:
    """Register the weather-independent catalogue operations."""
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("build", help="Build once from GeoNames, including France and Spain. No weather requests.")
    _cache(create)
    geonames_arguments(create)
    create.add_argument(
        "--upgrade", action="store_true", help="Replace a cities500 snapshot with allCountries and keep a local backup."
    )
    _cache(sub.add_parser("refresh", help="Download fresh GeoNames files and rebuild the catalogue without weather."))
    stats = sub.add_parser("stats", help="Inspect the saved snapshot and matched towns by country offline.")
    _cache(stats)
    parser.set_defaults(run=_catalogue)


def _catalogue(args: argparse.Namespace) -> int:
    root = args.settings.geonames_dir
    if args.action == "build":
        if args.catalogue_date and not args.geonames:
            msg = "Supply --geonames with --catalogue-date for local inputs."
            raise ValueError(msg)
        data = build(
            root,
            args.geonames,
            args.catalogue_date,
            upgrade=args.upgrade,
        )
    elif args.action == "refresh":
        data = refresh(root)
    else:
        data = manifest(root)
    sys.stdout.write(json.dumps({"directory": str(root), **data}, indent=2) + "\n")
    return 0


def _concurrency(value: str) -> Concurrency:
    if value == "auto":
        return "auto"
    if value.isdecimal() and 1 <= (limit := int(value)) <= MAX_CONCURRENCY:
        return limit
    msg = f"Choose auto or an integer from 1 to {MAX_CONCURRENCY}."
    raise ArgumentTypeError(msg)


def prefetch_arguments(parser: argparse.ArgumentParser, period: Callable[[argparse.Namespace], Period]) -> None:
    """Use the same inclusive UTC range selection as compare."""
    _cache(parser)
    parser.add_argument("--dataset", default=DATASET, help="Weather dataset (default ifs-europe).")
    parser.add_argument(
        "--concurrency",
        type=_concurrency,
        metavar="N|auto",
        help=f"Use 1-{MAX_CONCURRENCY} simultaneous requests (default {DEFAULT_CONCURRENCY}) or tune with auto.",
    )
    parser.add_argument(
        "--country", action="append", default=[], type=str.upper, help="Repeat a country code to narrow Europe."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Check coverage offline (default).")
    mode.add_argument(
        "--start-download", action="store_true", help="Fetch missing days from Tuks or resume this selection."
    )
    parser.set_defaults(run=lambda args: _prefetch(args, period))


def _prefetch(args: argparse.Namespace, resolve_period: Callable[[argparse.Namespace], Period]) -> int:
    if args.cancel:
        if args.end or args.country or args.concurrency or args.dry_run or args.start_download:
            msg = "Use --cancel only with --cache-dir and --dataset."
            raise ValueError(msg)
        state = cancel_download(ParquetCache(args.settings.cache, args.dataset))
        sys.stdout.write(json.dumps({"dataset": args.dataset, "state": state}) + "\n")
        return 0
    args.concurrency = args.concurrency or DEFAULT_CONCURRENCY
    return _selection(args, resolve_period(args))


def _selection(args: argparse.Namespace, period: Period) -> int:
    latest = last_day()
    if period.start < IFS_START or period.end > latest:
        msg = f"Choose UTC dates from {IFS_START} through {latest}."
        raise ValueError(msg)
    rows, metadata = evidence_rows(args.settings.geonames_dir)
    countries = set(args.country)
    available: set[str] = set()
    selected: set[str] = set()
    cells: set[str] = set()
    towns = 0
    for town in rows:
        available.add(town.country)
        if town.status == "matched" and (not countries or town.country in countries):
            towns += 1
            selected.add(town.country)
            cells.add(town.cell)
    if unknown := countries.difference(available):
        msg = f"Unknown country codes: {', '.join(sorted(unknown))}."
        raise ValueError(msg)
    if not towns:
        msg = "No matching towns with usable IFS cells."
        raise ValueError(msg)
    cache = ParquetCache(args.settings.cache, args.dataset)
    scope = Scope(cache.dataset, tuple(sorted(cells)), (period,))
    try:
        plan = preview(cache, scope)
    except duckdb.Error as exc:
        msg = "Cannot read cached weather. Check the dataset and its Parquet files."
        raise ValueError(msg) from exc
    summary = {k: v for k, v in plan.summary().items() if k not in {"periods", "town", "reference"}}
    summary.update(
        start=str(period.start),
        end=str(period.end),
        countries=sorted(countries or selected),
        catalogue_date=metadata["date"],
        concurrency=args.concurrency,
        towns=towns,
        state="preview" if plan.missing else "complete",
    )
    if args.start_download and plan.missing:
        summary.update(_download(cache, plan, args.concurrency, args.settings))
    sys.stdout.write(json.dumps(summary, indent=2) + "\n")
    return int(summary["state"] not in {"preview", "complete"})


def _progress_line(samples: deque[tuple[float, int]], status: dict[str, object]) -> str:
    """Estimate time left from recent cache publications in this invocation."""
    now = monotonic()
    remaining = cast("int", status["remaining"])
    attempts = cast("int", status["attempts"])
    samples.append((now, remaining))
    start, previous = samples[0]
    elapsed = now - start
    done = previous - remaining
    prefix = f"{remaining:,} cell-days remaining, {attempts:,} attempts"
    if "concurrency_limit" in status:
        prefix += f", auto limit {status['concurrency_limit']}"
    if not remaining:
        return f"{prefix}, ETA 00:00:00."
    if done <= 0 or elapsed <= 0:
        return f"{prefix}, ETA pending."
    rate = done / elapsed
    minutes, seconds = divmod(ceil(remaining / rate), 60)
    hours, minutes = divmod(minutes, 60)
    speed = f"{rate:,.0f}" if rate >= 1 else "<1"
    return f"{prefix}, {speed} cell-days/s, ETA {hours:02}:{minutes:02}:{seconds:02}."


def _download(cache: ParquetCache, plan: Plan, concurrency: Concurrency, settings: AppSettings) -> dict[str, object]:
    jobs = Jobs(
        cache,
        Lock(),
        concurrency=concurrency,
        diagnostics_enabled=settings.diagnostics_enabled,
        archive_endpoint=INTERNAL_ENDPOINT if settings.prefetch_route == "internal" else ENDPOINT,
    )
    limit = (
        f"auto concurrency (starting at {DEFAULT_CONCURRENCY}, maximum {MAX_CONCURRENCY})"
        if concurrency == "auto"
        else f"up to {concurrency} in flight"
    )
    sys.stderr.write(
        f"Prefetching {plan.missing:,} missing cell-days in {len(plan.batches):,} requests with {limit}.\n"
    )
    samples = deque([(monotonic(), plan.missing)], maxlen=_RATE_SAMPLES)
    jobs.start_or_resume(plan)
    try:
        while not jobs.wait(_PROGRESS_SECONDS):
            sys.stderr.write(_progress_line(samples, jobs.status()) + "\n")
    except KeyboardInterrupt:
        jobs.close()
    result = jobs.status()
    if result["state"] in {"active", "queued"}:
        result.update(state="failed", message="Weather worker exited unexpectedly. Check coverage and retry.")
    keys = ("state", "written", "remaining", "attempts", "retries", "message")
    if concurrency == "auto":
        keys += ("concurrency_limit",)
    return {key: result[key] for key in keys}
