# ruff: noqa: INP001 - invoked as a standalone discovery probe
"""Size town-linked model cells using a local GeoNames snapshot."""

import csv
import json
import sys
from argparse import ArgumentParser
from collections import Counter
from contextlib import nullcontext
from math import isfinite
from pathlib import Path
from statistics import median, quantiles
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.geonames import (
    ARCHIVE_BOUNDS,
    EVIDENCE_COLUMNS,
    IFS_CUTOFF_KM,
    digest,
    european_codes,
    matches,
)
from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.domain import IFS_MODEL, MODEL

if TYPE_CHECKING:
    from sunward.features.climate.grid import Era5Cell, IfsCell


def _match_towns(
    path: Path, countries: set[str], cutoff: float, model: str, outputs: tuple[Path | None, Path | None]
) -> tuple[Counter[Era5Cell | IfsCell], Counter[str], list[float]]:
    cells: Counter[Era5Cell | IfsCell] = Counter()
    unmatched: Counter[str] = Counter()
    distances = []
    towns_csv, evidence_csv = outputs
    with (
        towns_csv.open("x", encoding="utf-8", newline="") if towns_csv is not None else nullcontext() as output,
        evidence_csv.open("x", encoding="utf-8", newline="") if evidence_csv is not None else nullcontext() as evidence,
    ):
        writer = csv.writer(output) if output is not None else None
        evidence_writer = csv.writer(evidence) if evidence is not None else None
        if writer is not None:
            writer.writerow(COLUMNS)
        if evidence_writer is not None:
            evidence_writer.writerow(EVIDENCE_COLUMNS)
        for match in matches(path, countries, cutoff, model):
            if match.cell and match.distance is not None and match.status == "matched":
                cells[match.cell] += 1
                distances.append(match.distance)
            else:
                unmatched[match.status] += 1
            if writer is not None and match.cell and match.status != "cell_outside_archive":
                writer.writerow(match.point)
            if evidence_writer is not None:
                centre = match.cell.cell_id if match.cell else ""
                distance = round(match.distance, 3) if match.distance is not None else ""
                evidence_writer.writerow((*match.point, match.country, match.feature, centre, distance, match.status))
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
    parser.add_argument("cities", type=Path, help="Local GeoNames allCountries.zip or cities500.zip.")
    parser.add_argument("country_info", type=Path, help="Local GeoNames countryInfo.txt.")
    parser.add_argument("--model", choices=(MODEL, IFS_MODEL), default=MODEL)
    parser.add_argument(
        "--include-country", default=[], action="append", help="Additional country code. Repeat as needed."
    )
    parser.add_argument(
        "--exclude-country", default=[], action="append", help="Country code to omit. Repeat as needed."
    )
    parser.add_argument("--max-distance-km", type=float, help="Defaults to 9 km for IFS and 25 km for ERA5.")
    parser.add_argument("--cells-csv", type=Path, help="Write candidate native centres to a new shortlist CSV.")
    parser.add_argument("--towns-csv", type=Path, help="Write in-bounds candidate towns with their GeoNames IDs.")
    parser.add_argument(
        "--evidence-csv", type=Path, help="Write matching evidence for every town in the selected countries."
    )
    args = parser.parse_args()
    if args.max_distance_km is None:
        args.max_distance_km = IFS_CUTOFF_KM if args.model == IFS_MODEL else 25.0
    if not isfinite(args.max_distance_km) or args.max_distance_km <= 0:
        parser.error("--max-distance-km must be finite and positive.")
    outputs = [path.resolve() for path in (args.cells_csv, args.towns_csv, args.evidence_csv) if path is not None]
    if len(set(outputs)) != len(outputs) or any(output.exists() for output in outputs):
        parser.error("Choose distinct output paths that do not already exist.")
    countries = (european_codes(args.country_info) | set(args.include_country)) - set(args.exclude_country)
    cells, unmatched, distances = _match_towns(
        args.cities, countries, args.max_distance_km, args.model, (args.towns_csv, args.evidence_csv)
    )
    if args.cells_csv is not None:
        _write_cells(args.cells_csv, cells, args.model)
    report = {
        "cities_sha256": digest(args.cities),
        "country_info_sha256": digest(args.country_info),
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
