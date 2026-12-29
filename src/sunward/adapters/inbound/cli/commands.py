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

from sunward.adapters.inbound.cli.discovery import catalogue_arguments, geonames_arguments, prefetch_arguments
from sunward.adapters.inbound.cli.report import ComparisonReport, HistoryReport, render_history_report, render_report
from sunward.diagnostics import current, failure_stage
from sunward.features.climate.adapters.analysis import RANKINGS, compare
from sunward.features.climate.adapters.archive import (
    endpoint_url,
    fetch_archive,
    fetch_grid_tile_with_retries,
    fetch_with_retries,
)
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.history import calendar_windows, compare_history
from sunward.features.climate.adapters.shortlist import check_exports, read_shortlist
from sunward.features.climate.adapters.towns import TownSelection, export_town_shortlist
from sunward.features.climate.application import ArchiveError, archive_summary, import_archives, import_grid
from sunward.features.climate.domain import IFS_MODEL, IFS_START, MODEL, SANREMO, Period, Thresholds, parse_date
from sunward.features.climate.grid import grid_cell_type
from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter import EnvSettingsAdapter
from sunward.features.runtime_configuration.application.exceptions import ConfigurationError

if TYPE_CHECKING:
    import argparse

    from sunward.features.climate.application import GridImportProgress


_GRID_PROGRESS_INTERVAL = 25
_PERIODS = ("winter", *(f"{month:02}" for month in range(1, 13)))


def configure_runtime(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Resolve one settings snapshot after parsing the selected command."""
    options = {name: getattr(args, name) for name in ("cache", "assets", "port") if hasattr(args, name)}
    fields = ["diagnostics_enabled", *options]
    if args.command in {"diagnose", "import", "import-grid"}:
        fields.append("open_meteo_base_url")
    if args.command == "prefetch" and args.start_download:
        fields.append("prefetch_route")
    try:
        args.settings = EnvSettingsAdapter().load(*fields, **options)
    except ConfigurationError as exc:
        parser.error(str(exc))


def configure_commands(parser: argparse.ArgumentParser) -> None:
    """Install commands for archive diagnostics and the offline workflow."""
    commands = parser.add_subparsers(dest="command")
    explore = commands.add_parser("explore", help="Open the local climate explorer.")
    _explore_arguments(explore)
    catalogue_arguments(commands.add_parser("catalogue", help="Build, refresh or inspect the European town catalogue."))
    prefetch = commands.add_parser(
        "prefetch", allow_abbrev=False, help="Preview missing IFS weather, start a download or cancel it."
    )
    _period_arguments(prefetch, allow_cancel=True)
    prefetch_arguments(prefetch, _comparison_period)

    diagnostic = commands.add_parser("diagnose", help="Check the Sanremo daily archive response.")
    diagnostic.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    diagnostic.add_argument("--start", type=parse_date, default=date(2025, 12, 29))
    diagnostic.add_argument("--end", type=parse_date, default=date(2025, 12, 31))
    diagnostic.set_defaults(run=_diagnose)

    importer = commands.add_parser("import", help="Import a CSV shortlist into the local Parquet cache.")
    _shortlist_arguments(importer)
    importer.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    importer.add_argument("--archive-revision", help="Identity of the IFS archive used by this dataset.")
    importer.add_argument("--start", type=parse_date, required=True)
    importer.add_argument("--end", type=parse_date, required=True)
    importer.set_defaults(run=_import)

    grid = commands.add_parser("import-grid", help="Import explicit native grid cells in bounded batches.")
    _shortlist_arguments(grid, default_dataset=None)
    grid.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    grid.add_argument("--start", type=parse_date, required=True)
    grid.add_argument("--end", type=parse_date, required=True)
    grid.add_argument("--archive-revision", required=True, help="Identity of the mounted archive snapshot for resume.")
    grid.add_argument("--progress", action="store_true", help="Show grid import progress on stderr.")
    grid.set_defaults(run=_import_grid)

    comparison = commands.add_parser("compare", help="Compare and optionally export cached daily metrics.")
    _shortlist_arguments(comparison)
    _period_arguments(comparison)
    _ranking_arguments(comparison)
    comparison.set_defaults(run=_compare)

    history = commands.add_parser(
        "compare-history", help="Compare archived months and winters across calendar windows."
    )
    _history_arguments(history)
    history.set_defaults(run=_compare_history)

    towns = commands.add_parser("shortlist-towns", help="Export towns served by ranked grid cells.")
    towns.add_argument("towns", type=Path, help="Candidate towns using the shortlist CSV schema.")
    towns.add_argument("rankings", type=Path, help="Cell rankings from compare-history.")
    towns.add_argument("--end-year", type=int, required=True)
    towns.add_argument("--window-years", type=int, required=True)
    towns.add_argument("--period", choices=_PERIODS, required=True)
    towns.add_argument(
        "--max-rank", type=int, required=True, help="Include all eligible towns at this cell rank or better."
    )
    towns.add_argument("--max-distance-km", type=float, required=True)
    towns.add_argument("--csv", type=Path, required=True, help="Output shortlist.")
    towns.add_argument("--evidence", type=Path, required=True, help="Write matching evidence for all candidate towns.")
    towns.add_argument("--verify-with", type=Path, help="Town results from a bounded compare CSV.")
    towns.set_defaults(run=_shortlist_towns)


def _history_arguments(history: argparse.ArgumentParser) -> None:
    _shortlist_arguments(history)
    _ranking_arguments(history)
    history.add_argument("--end-year", type=int, required=True, help="Final calendar year shared by all windows.")
    history.add_argument(
        "--window-years",
        action="append",
        type=int,
        required=True,
        help="Window length. Repeat to compare multiple lengths.",
    )
    history.add_argument(
        "--reference-id", default=SANREMO.location_id, help="Location or native-cell ID to mark as the reference."
    )
    history.add_argument(
        "--reliability",
        choices=_PERIODS,
        help="Show yearly totals, worst, median, spread and longest gloomy spell for one month or winter.",
    )


def _shortlist_towns(args: argparse.Namespace) -> int:
    selection = TownSelection(
        args.end_year, args.window_years, args.period, args.max_rank, args.max_distance_km, args.verify_with
    )
    summary = export_town_shortlist(args.towns, args.rankings, selection, shortlist=args.csv, evidence=args.evidence)
    _write_json(summary)
    return 0


def _ranking_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--rank-by", choices=RANKINGS, default="sunny-days")
    parser.add_argument("--csv", type=Path, help="Write this comparison to CSV.")
    for name, value in asdict(Thresholds()).items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=float, default=value)


def _shortlist_arguments(parser: argparse.ArgumentParser, *, default_dataset: str | None = "pilot") -> None:
    parser.add_argument("shortlist", type=Path, help="Shortlist CSV.")
    parser.add_argument(
        "--dataset", default=default_dataset, required=default_dataset is None, help="Cache dataset ID."
    )
    parser.add_argument("--cache-dir", dest="cache", metavar="DIR", help="Local Parquet cache directory.")


def _archive_period(args: argparse.Namespace) -> Period:
    period = Period(args.start, args.end)
    if args.model == IFS_MODEL and period.start < IFS_START:
        msg = f"ECMWF IFS imports start on {IFS_START}."
        raise ValueError(msg)
    return period


def _diagnose(args: argparse.Namespace) -> int:
    period = _archive_period(args)
    endpoint = endpoint_url(args.settings.require_archive_url())
    report: dict[str, object] = {
        "endpoint": str(endpoint),
        "requested_coordinates": [SANREMO.latitude, SANREMO.longitude],
        "requested_dates": [period.start.isoformat(), period.end.isoformat()],
    }
    if args.model == IFS_MODEL:
        report["model"] = args.model
    try:
        with httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
            result = fetch_archive(client, endpoint, SANREMO, period, model=args.model)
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
    period = _archive_period(args)
    locations = read_shortlist(args.shortlist)
    endpoint = endpoint_url(args.settings.require_archive_url())
    cache = ParquetCache(args.settings.cache, args.dataset)
    revision = (args.archive_revision or "").strip()
    with cache.lock_import(), httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
        with failure_stage("binding"):
            cache.bind_towns(str(endpoint), model=args.model, archive_revision=revision)
        fetch = partial(fetch_with_retries, client, endpoint, model=args.model)
        summary, complete = import_archives(cache, locations, period, fetch, str(endpoint))
    if args.model == IFS_MODEL:
        summary["model"] = args.model
        summary["source"] = str(endpoint)
        summary["archive_revision"] = revision
    _write_json(summary)
    return int(not complete)


def _import_grid(args: argparse.Namespace) -> int:
    period = _archive_period(args)
    if period.days > 366:  # noqa: PLR2004 - a single calendar year bounds each tile request
        msg = "Grid import windows must be at most 366 days."
        raise ValueError(msg)
    cells = read_shortlist(args.shortlist)
    cell_type = grid_cell_type(args.model)
    for location in cells:
        cell = cell_type.nearest(location.latitude, location.longitude)
        if not cell.matches_centre(location.latitude, location.longitude) or location.location_id != cell.cell_id:
            msg = f"{location.location_id!r}: expected native centre {cell.centre} and cell ID {cell.cell_id}."
            raise ValueError(msg)
    cache = ParquetCache(args.settings.cache, args.dataset)
    endpoint = endpoint_url(args.settings.require_archive_url())
    revision = args.archive_revision.strip()
    progress = partial(_grid_progress, period, show=args.progress) if args.progress or current() else None
    with cache.lock_import(), httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
        with failure_stage("binding"):
            cache.bind_grid(str(endpoint), revision, model=args.model)
        fetch = partial(fetch_grid_tile_with_retries, client, endpoint, model=args.model)
        summary, complete = import_grid(cache, cells, period, fetch, str(endpoint), progress=progress)
    if args.model == IFS_MODEL:
        summary["model"] = args.model
    _write_json({"archive_revision": revision, **summary})
    return int(not complete)


def _grid_progress(period: Period, progress: GridImportProgress, *, show: bool) -> None:
    if event := current():
        event.expected_cells = progress.expected_cells
        event.cached_cells = progress.cached_cells
        event.complete_cells = progress.complete_cells
    finished = progress.finished_tiles
    if show and (finished in (1, progress.expected_tiles) or finished % _GRID_PROGRESS_INTERVAL == 0):
        print(  # noqa: T201 - optional CLI progress uses a separate output stream
            f"import-grid {period.start} to {period.end} | "
            f"tiles processed {finished}/{progress.expected_tiles} | "
            f"cells complete {progress.complete_cells}/{progress.expected_cells} "
            f"({progress.cached_cells} cached) | cells to retry {progress.retry_cells}",
            file=sys.stderr,
            flush=True,
        )


def _period_arguments(comparison: argparse.ArgumentParser, *, allow_cancel: bool = False) -> None:
    period = comparison.add_mutually_exclusive_group(required=True)
    period.add_argument("--year", type=int)
    period.add_argument("--month", metavar="YYYY-MM")
    period.add_argument("--start", type=parse_date)
    if allow_cancel:
        period.add_argument(
            "--cancel", action="store_true", help="Stop the download and forget its checkpoint. Keep cached weather."
        )
    comparison.add_argument("--end", type=parse_date)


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
    if args.csv is not None:
        check_exports((args.shortlist,), args.csv)
    period = _comparison_period(args)
    locations = read_shortlist(args.shortlist)
    cache = ParquetCache(args.settings.cache, args.dataset)
    thresholds = _thresholds(args)
    rows = compare(cache, locations, period, thresholds, args.rank_by)
    render_report(
        ComparisonReport(rows, cache.dataset, period, thresholds, args.rank_by, cache.model, cache.archive_revision),
        args.csv,
    )
    return 0


def _compare_history(args: argparse.Namespace) -> int:
    if args.csv is not None:
        check_exports((args.shortlist,), args.csv)
    windows = calendar_windows(args.end_year, args.window_years)
    locations = read_shortlist(args.shortlist)
    cache = ParquetCache(args.settings.cache, args.dataset)
    model = cache.model
    if model == IFS_MODEL and any(window.start < IFS_START for window in windows):
        msg = f"ECMWF IFS comparison windows must start on or after {IFS_START}."
        raise ValueError(msg)
    thresholds = _thresholds(args)
    groups = compare_history(cache, locations, windows, thresholds, args.rank_by, reliability_period=args.reliability)
    render_history_report(
        HistoryReport(
            groups,
            cache.dataset,
            thresholds,
            args.rank_by,
            args.reference_id,
            cache.archive_revision,
            model,
            reliability=args.reliability is not None,
        ),
        args.csv,
    )
    return 0


def _thresholds(args: argparse.Namespace) -> Thresholds:
    return Thresholds(**{name: getattr(args, name) for name in asdict(Thresholds())})


def _write_json(report: object) -> None:
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


def _explore(args: argparse.Namespace) -> int:
    from sunward.bootstrap.explorer import launch  # noqa: PLC0415 - keep browser imports off CLI paths

    return launch(
        args.settings,
        browser=not args.no_browser,
        dataset=args.dataset,
        december_study=args.december_study,
        geonames=args.geonames,
        catalogue_date=args.catalogue_date,
    )


def _explore_arguments(explore: argparse.ArgumentParser) -> None:
    explore.add_argument(
        "--december-study", action="store_true", help="Replay the original December catalogue and country defaults."
    )
    explore.add_argument("--assets", metavar="DIR")
    explore.add_argument("--cache-dir", dest="cache", metavar="DIR")
    explore.add_argument(
        "--dataset", help="Defaults to ifs-europe with a built catalogue, otherwise the December study."
    )
    explore.add_argument("--port", type=int)
    explore.add_argument("--no-browser", action="store_true")
    geonames_arguments(explore)
    explore.set_defaults(run=_explore)
