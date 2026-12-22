"""Map a dated GeoNames catalogue to native climate grid centres."""

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import file_digest
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.grid import Era5Cell, IfsCell, grid_cell_type

ARCHIVE_BOUNDS = (27, -32, 82, 60)
EVIDENCE_COLUMNS = (*COLUMNS, "country_code", "feature_code", "cell_id", "distance_km", "status")


def european_codes(path: Path) -> set[str]:
    """Read GeoNames country codes classified as European."""
    with path.open(encoding="utf-8") as handle:
        rows = csv.reader((line for line in handle if not line.startswith("#")), delimiter="\t")
        return {row[0] for row in rows if row and row[8] == "EU"}


def digest(path: Path) -> str:
    """Identify a catalogue input independently of its location."""
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def _in_archive(latitude: float, longitude: float) -> bool:
    south, west, north, east = ARCHIVE_BOUNDS
    return south <= latitude < north and west <= longitude < east


def _match_status(cell: Era5Cell | IfsCell, distance: float, cutoff: float) -> str:
    if not _in_archive(*cell.centre):
        return "cell_outside_archive"
    return "over_distance_cutoff" if distance > cutoff else "matched"


@dataclass(frozen=True, slots=True)
class Match:
    """A populated place with its nearest centre or a reason for exclusion."""

    point: tuple[str, str, float, float]
    country: str
    feature: str
    cell: Era5Cell | IfsCell | None
    distance: float | None
    status: str


def matches(path: Path, countries: set[str], cutoff: float, model: str) -> Iterator[Match]:
    """Yield the full matching evidence, including out-of-bounds places."""
    cell_type = grid_cell_type(model)
    with (
        ZipFile(path) as archive,
        archive.open("cities500.txt") as stream,
        TextIOWrapper(stream, encoding="utf-8") as handle,
    ):
        for town in csv.reader(handle, delimiter="\t"):
            if town[6] != "P" or town[8] not in countries:
                continue
            latitude, longitude = float(town[4]), float(town[5])
            location = (town[0], town[1], latitude, longitude)
            if not _in_archive(latitude, longitude):
                yield Match(location, town[8], town[7], None, None, "outside_archive")
                continue
            cell = cell_type.nearest(latitude, longitude)
            distance = cell.distance_km(latitude, longitude)
            yield Match(location, town[8], town[7], cell, distance, _match_status(cell, distance, cutoff))
