"""Map a dated GeoNames catalogue to native climate grid centres."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from hashlib import file_digest
from io import TextIOWrapper
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.grid import Era5Cell, IfsCell, grid_cell_type

_ADMIN1 = 10
_POPULATION = 14
IFS_CUTOFF_KM = 9.0
ARCHIVE_BOUNDS = (27, -32, 82, 60)
EVIDENCE_COLUMNS = (*COLUMNS, "country_code", "feature_code", "cell_id", "distance_km", "status")


def _records(lines: Iterable[str]) -> Iterator[list[str]]:
    # Both GeoNames files use unquoted tabs. Country is field nine in the
    # cities file and continent is field nine in the country file.
    minimum = 9
    for number, line in enumerate(lines, start=1):
        if line.startswith("#") or not line.strip():
            continue
        row = line.rstrip("\r\n").split("\t")
        if len(row) < minimum:
            msg = f"Incomplete GeoNames record on line {number}."
            raise ValueError(msg)
        yield row


def european_codes(path: Path) -> set[str]:
    """Read GeoNames country codes classified as European."""
    with path.open(encoding="utf-8") as handle:
        return {row[0] for row in _records(handle) if row[8] == "EU"}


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
    admin1: str = ""
    population: str = ""


def matches(path: Path, countries: set[str], cutoff: float, model: str) -> Iterator[Match]:
    """Yield the full matching evidence, including out-of-bounds places."""
    cell_type = grid_cell_type(model)
    try:
        with (
            ZipFile(path) as archive,
            archive.open("cities500.txt") as stream,
            TextIOWrapper(stream, encoding="utf-8") as handle,
        ):
            yield from _match_places(_records(handle), countries, cutoff, cell_type)
    except (BadZipFile, KeyError) as exc:
        msg = "Expected a GeoNames cities500.zip containing cities500.txt."
        raise ValueError(msg) from exc


def _match_places(
    rows: Iterable[list[str]], countries: set[str], cutoff: float, cell_type: type[Era5Cell] | type[IfsCell]
) -> Iterator[Match]:
    for town in rows:
        if town[6] != "P" or town[8] not in countries:
            continue
        latitude, longitude = float(town[4]), float(town[5])
        location = (town[0], town[1], latitude, longitude)
        admin1 = town[_ADMIN1] if len(town) > _ADMIN1 else ""
        population = town[_POPULATION] if len(town) > _POPULATION else ""
        if not _in_archive(latitude, longitude):
            yield Match(location, town[8], town[7], None, None, "outside_archive", admin1, population)
            continue
        cell = cell_type.nearest(latitude, longitude)
        distance = cell.distance_km(latitude, longitude)
        yield Match(
            location, town[8], town[7], cell, distance, _match_status(cell, distance, cutoff), admin1, population
        )
