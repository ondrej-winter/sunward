# ruff: noqa: INP001 - invoked as a standalone discovery probe
"""Size town-linked model cells using a local GeoNames snapshot."""

import csv
import json
import sys
from argparse import ArgumentParser
from collections import Counter
from contextlib import nullcontext
from hashlib import file_digest
from io import TextIOWrapper
from math import isfinite
from pathlib import Path
from statistics import median, quantiles
from zipfile import ZipFile

from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.domain import IFS_MODEL, MODEL
from sunward.features.climate.grid import Era5Cell, IfsCell, grid_cell_type

ARCHIVE_BOUNDS = (27, -32, 82, 60)
EVIDENCE_COLUMNS = (*COLUMNS, "country_code", "feature_code", "cell_id", "distance_km", "status")


def _european_codes(path: Path) -> set[str]:
    with path.open(encoding="utf-8") as handle:
        rows = csv.reader((line for line in handle if not line.startswith("#")), delimiter="\t")
        return {row[0] for row in rows if row and row[8] == "EU"}


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def _in_archive(latitude: float, longitude: float) -> bool:
    south, west, north, east = ARCHIVE_BOUNDS
    return south <= latitude < north and west <= longitude < east


def _match_status(cell: Era5Cell | IfsCell, distance: float, cutoff: float) -> str:
    if not _in_archive(*cell.centre):
        return "cell_outside_archive"
    return "over_distance_cutoff" if distance > cutoff else "matched"


def _match_towns(
    path: Path, countries: set[str], cutoff: float, model: str, outputs: tuple[Path | None, Path | None]
) -> tuple[Counter[Era5Cell | IfsCell], Counter[str], list[float]]:
    cells: Counter[Era5Cell | IfsCell] = Counter()
    unmatched: Counter[str] = Counter()
    distances = []
    cell_type = grid_cell_type(model)
    towns_csv, evidence_csv = outputs
    with (
        ZipFile(path) as archive,
        archive.open("cities500.txt") as stream,
        TextIOWrapper(stream, encoding="utf-8") as handle,
        towns_csv.open("x", encoding="utf-8", newline="") if towns_csv is not None else nullcontext() as output,
        evidence_csv.open("x", encoding="utf-8", newline="") if evidence_csv is not None else nullcontext() as evidence,
    ):
        writer = csv.writer(output) if output is not None else None
        evidence_writer = csv.writer(evidence) if evidence is not None else None
        if writer is not None:
            writer.writerow(COLUMNS)
        if evidence_writer is not None:
            evidence_writer.writerow(EVIDENCE_COLUMNS)
        for town in csv.reader(handle, delimiter="\t"):
            if town[6] != "P" or town[8] not in countries:
                continue
            latitude, longitude = float(town[4]), float(town[5])
            location = (town[0], town[1], latitude, longitude)
            metadata = (town[8], town[7])
            if not _in_archive(latitude, longitude):
                unmatched["outside_archive"] += 1
                if evidence_writer is not None:
                    evidence_writer.writerow((*location, *metadata, "", "", "outside_archive"))
                continue
            cell = cell_type.nearest(latitude, longitude)
            distance = cell.distance_km(latitude, longitude)
            status = _match_status(cell, distance, cutoff)
            if status == "matched":
                cells[cell] += 1
                distances.append(distance)
            else:
                unmatched[status] += 1
            if writer is not None and status != "cell_outside_archive":
                writer.writerow(location)
            if evidence_writer is not None:
                evidence_writer.writerow((*location, *metadata, cell.cell_id, round(distance, 3), status))
    return cells, unmatched, distances


def _write_cells(destination: Path, cells: Counter[Era5Cell | IfsCell], model: str) -> None:
    label = "ECMWF IFS" if model == IFS_MODEL else "ERA5"
    with destination.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for cell in sorted(cells, key=lambda item: (item.row, item.column)):
            lat, lon = cell.centre
            writer.writerow((cell.cell_id, f"{label} {lat:g},{lon:g}", lat, lon))


def main() -> None:
    """Report tentative town counts, distances and shared-cell counts."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cities", type=Path, help="Local GeoNames cities500.zip.")
    parser.add_argument("country_info", type=Path, help="Local GeoNames countryInfo.txt.")
    parser.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    parser.add_argument(
        "--include-country", default=[], action="append", help="Additional country code. Repeat as needed."
    )
    parser.add_argument(
        "--exclude-country", default=[], action="append", help="Country code to omit. Repeat as needed."
    )
    parser.add_argument("--max-distance-km", type=float, default=25.0)
    parser.add_argument("--cells-csv", type=Path, help="Write candidate native centres to a new shortlist CSV.")
    parser.add_argument("--towns-csv", type=Path, help="Write in-bounds candidate towns with their GeoNames IDs.")
    parser.add_argument(
        "--evidence-csv", type=Path, help="Write matching evidence for every town in the selected countries."
    )
    args = parser.parse_args()
    if not isfinite(args.max_distance_km) or args.max_distance_km <= 0:
        parser.error("--max-distance-km must be finite and positive.")
    outputs = [path.resolve() for path in (args.cells_csv, args.towns_csv, args.evidence_csv) if path is not None]
    if len(set(outputs)) != len(outputs) or any(output.exists() for output in outputs):
        parser.error("Choose distinct output paths that do not already exist.")
    countries = (_european_codes(args.country_info) | set(args.include_country)) - set(args.exclude_country)
    cells, unmatched, distances = _match_towns(
        args.cities, countries, args.max_distance_km, args.model, (args.towns_csv, args.evidence_csv)
    )
    if args.cells_csv is not None:
        _write_cells(args.cells_csv, cells, args.model)
    report = {
        "cities_sha256": _sha256(args.cities),
        "country_info_sha256": _sha256(args.country_info),
        "country_codes": sorted(countries),
        "model": args.model,
        "archive_bounds": ARCHIVE_BOUNDS,
        "max_distance_km": args.max_distance_km,
        "matched_towns": sum(cells.values()),
        "candidate_cells": len(cells),
        "shared_cells": sum(count > 1 for count in cells.values()),
        "towns_in_shared_cells": sum(count for count in cells.values() if count > 1),
        "unmatched_towns": unmatched,
        "median_distance_km": round(median(distances), 3) if distances else None,
        "p95_distance_km": round(quantiles(distances, n=20)[18], 3) if distances else None,
        "max_observed_distance_km": round(max(distances), 3) if distances else None,
    }
    sys.stdout.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
