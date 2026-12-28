# ruff: noqa: INP001 - invoked as a standalone deployment script
"""Verify a bounded group of native cells against the shortlist API."""

from __future__ import annotations

import csv
import json
import sys
from argparse import ArgumentParser
from collections import Counter
from datetime import date
from functools import partial
from itertools import product
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter
from typing import TYPE_CHECKING

import httpx

from sunward.features.climate.adapters.archive import endpoint_url, fetch_archive, fetch_grid_tile
from sunward.features.climate.adapters.shortlist import COLUMNS, read_shortlist
from sunward.features.climate.application import GRID_TILE_CELLS
from sunward.features.climate.domain import IFS_MODEL, IFS_START, MODEL, SANREMO, UNITS, Location, Period, parse_date
from sunward.features.climate.grid import IfsCell, grid_cell_type
from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter import EnvSettingsAdapter
from sunward.features.runtime_configuration.application.exceptions import ConfigurationError

if TYPE_CHECKING:
    from collections.abc import Callable

    from sunward.features.climate.domain import ArchiveResult

ERA5_TILE = tuple((latitude / 4, longitude / 4) for latitude, longitude in product(range(174, 178), range(29, 34)))
ERA5_CENTRES = ((43.5, 7.75), (43.75, 7.75), (44.25, 7.75))
TOWNS = (
    SANREMO,
    Location("3171839", "Ospedaletti", 43.80221, 7.71830),
    Location("genoa", "Genoa", 44.40478, 8.94439),
)
SEBORGA = Location("3166848", "Seborga", 43.8273, 7.69585)


def _sample(model: str) -> tuple[tuple[Location, ...], tuple[Location, ...], tuple[Location, ...]]:
    grid, centres, towns = ERA5_TILE, ERA5_CENTRES, TOWNS
    cell_type = grid_cell_type(model)
    if model == IFS_MODEL:
        grid = tuple(IfsCell(row, column).centre for row, column in product(range(655, 659), range(55, 60)))
        centres = grid[0], cell_type.nearest(SANREMO.latitude, SANREMO.longitude).centre, grid[-1]
        towns = (*TOWNS, SEBORGA)
    locations = {
        coordinates: Location(cell_type.nearest(*coordinates).cell_id, "Native cell", *coordinates)
        for coordinates in grid
    }
    return tuple(locations.values()), tuple(locations[coordinates] for coordinates in centres), towns


def _sample_town_cells(towns: list[Location], model: str) -> tuple[tuple[Location, ...], tuple[Location, ...]]:
    cell_type = grid_cell_type(model)
    cells = dict.fromkeys(cell_type.nearest(town.latitude, town.longitude) for town in towns)
    tile = tuple(Location(cell.cell_id, "Native cell", *cell.centre) for cell in cells)
    centre_indices = sorted({0, len(tile) // 2, len(tile) - 1})
    return tile, tuple(tile[index] for index in centre_indices)


def _require_coverage(result: ArchiveResult, label: str) -> None:
    if result.status != "complete":
        msg = f"Incomplete archive response for {label}: {result.status}, {result.issues}, {result.coverage()}"
        raise ValueError(msg)


def _returned_centre(result: ArchiveResult, model: str) -> tuple[float, float]:
    cell = grid_cell_type(model).nearest(*result.coordinates)
    if not cell.matches_centre(*result.coordinates):
        msg = f"The archive returned coordinates outside the native grid: {result.coordinates}."
        raise ValueError(msg)
    return cell.centre


def _verify_match(tile: ArchiveResult, shortlist: ArchiveResult) -> None:
    if (tile.rows, tile.units) != (shortlist.rows, shortlist.units):
        msg = f"Tile and shortlist differed at {tile.coordinates}."
        raise ValueError(msg)


def _match_shortlist(
    cells: dict[tuple[float, float], ArchiveResult],
    centres: tuple[Location, ...],
    towns: tuple[Location, ...],
    fetch: Callable[[Location], ArchiveResult],
    model: str,
) -> dict[Location, tuple[float, float]]:
    for location in centres:
        result = fetch(location)
        _require_coverage(result, location.location_id)
        coordinates = (location.latitude, location.longitude)
        if _returned_centre(result, model) != coordinates:
            msg = f"An individual native-centre request moved {location.location_id} to {result.coordinates}."
            raise ValueError(msg)
        _verify_match(cells[coordinates], result)
    matches = {}
    for town in towns:
        result = fetch(town)
        _require_coverage(result, town.name)
        coordinates = _returned_centre(result, model)
        if coordinates in cells:
            _verify_match(cells[coordinates], result)
        matches[town] = coordinates
    return matches


def _write_csv(path: Path, cells: dict[tuple[float, float], ArchiveResult]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["latitude", "longitude", "date", *UNITS])
        for (latitude, longitude), result in cells.items():
            for day, daily in result.rows.items():
                writer.writerow([latitude, longitude, day, *(daily[field] for field in UNITS)])


def _endpoint(parser: ArgumentParser) -> httpx.URL:
    try:
        settings = EnvSettingsAdapter().load("open_meteo_base_url")
    except ConfigurationError as exc:
        parser.error(str(exc))
    return endpoint_url(settings.require_archive_url())


def main() -> None:
    """Measure one bounded request and compare the daily fields exactly."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    parser.add_argument("--start", type=parse_date, default=date(2025, 1, 1))
    parser.add_argument("--end", type=parse_date, default=date(2025, 12, 31))
    parser.add_argument("--towns", type=Path, help="Shortlist CSV for a representative sample of up to 20 towns.")
    parser.add_argument("--output", type=Path, required=True, help="New directory for the raw tile and CSV.")
    args = parser.parse_args()
    period = Period(args.start, args.end)
    if period.days > 366:  # noqa: PLR2004 - a single calendar year bounds the request
        parser.error("Choose at most 366 days for the benchmark.")
    if args.model == IFS_MODEL and period.start < IFS_START:
        parser.error(f"Choose an IFS start date on or after {IFS_START}.")
    if args.output.exists():
        parser.error("Choose a new output directory.")
    if args.towns is None:
        tile, centres, towns = _sample(args.model)
    else:
        town_list = read_shortlist(args.towns)
        if len(town_list) > GRID_TILE_CELLS:
            parser.error(f"Choose at most {GRID_TILE_CELLS} towns for the benchmark.")
        tile, centres = _sample_town_cells(town_list, args.model)
        towns = tuple(town_list)
    endpoint = _endpoint(parser)
    responses: list[httpx.Response] = []
    started = perf_counter()
    with httpx.Client(
        timeout=httpx.Timeout(30, connect=5), follow_redirects=False, event_hooks={"response": [responses.append]}
    ) as client:
        cells = fetch_grid_tile(client, endpoint, tile, period, model=args.model)
        tile_elapsed = perf_counter() - started
        for coordinates, result in cells.items():
            _require_coverage(result, str(coordinates))
        fetch = partial(fetch_archive, client, endpoint, period=period, model=args.model)
        matches = _match_shortlist(cells, centres, towns, fetch, args.model)

    args.output.mkdir(parents=True)
    raw = args.output / "tile.json"
    raw.write_bytes(responses[0].content)
    export = args.output / "tile.csv"
    _write_csv(export, cells)
    with (args.output / "cells.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        writer.writerows((cell.location_id, cell.name, cell.latitude, cell.longitude) for cell in tile)

    match_count = Counter(coordinates for coordinates in matches.values() if coordinates in cells)
    cell_type = grid_cell_type(args.model)
    peak_rss = getrusage(RUSAGE_SELF).ru_maxrss
    report = {
        "endpoint": str(endpoint),
        "model": args.model,
        "period": [period.start.isoformat(), period.end.isoformat()],
        "cell_days": len(cells) * period.days,
        "exact_native_cell_checks": len(centres),
        "towns": {
            (town.name if args.towns is None else town.location_id): {
                "name": town.name,
                "returned_cell": coordinates,
                "within_tile": coordinates in cells,
                "shared_cell": match_count[coordinates] > 1,
                "predicted_cell_id": cell_type.nearest(town.latitude, town.longitude).cell_id,
                "returned_cell_id": cell_type.nearest(*coordinates).cell_id,
            }
            for town, coordinates in matches.items()
        },
        "tile_response_bytes": raw.stat().st_size,
        "tile_wire_bytes": responses[0].num_bytes_downloaded,
        "tile_elapsed_seconds": round(tile_elapsed, 3),
        "csv_bytes": export.stat().st_size,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "peak_rss_bytes": peak_rss if sys.platform == "darwin" else peak_rss * 1024,
    }
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    if args.towns is not None and any(
        coordinates != cell_type.nearest(town.latitude, town.longitude).centre for town, coordinates in matches.items()
    ):
        sys.exit("One or more towns resolved to a different cell. See the JSON report.")


if __name__ == "__main__":
    main()
