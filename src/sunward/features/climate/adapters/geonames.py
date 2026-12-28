"""Map a dated GeoNames catalogue to native climate grid centres."""

from dataclasses import dataclass
from hashlib import file_digest
from io import TextIOWrapper
from typing import TYPE_CHECKING
from zipfile import BadZipFile, ZipFile
lazy from pathlib import Path

from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.grid import Era5Cell, IfsCell, grid_cell_type

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

ALL_COUNTRIES = "allCountries.zip"
CITIES500 = "cities500.zip"
DETAIL_COLUMNS = (
    "admin1_code",
    "admin2_code",
    "admin3_code",
    "admin4_code",
    "population",
    "elevation_m",
    "dem_m",
    "timezone",
    "modification_date",
)
_DETAIL_START = 10
_FIELD_COUNT = _DETAIL_START + len(DETAIL_COLUMNS)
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


def source_archive(directory: Path, *, december: bool = False) -> Path:
    """Prefer the complete archive, retaining cities500 for old snapshots and replay."""
    legacy = directory / CITIES500
    complete = directory / ALL_COUNTRIES
    return legacy if december or (legacy.exists() and not complete.exists()) else complete


@dataclass(frozen=True, slots=True)
class Feature:
    """One GeoNames administrative or populated feature with its original detail fields."""

    point: tuple[str, str, float, float]
    country: str
    category: str
    code: str
    details: tuple[str, ...]

    def match(self, cell_type: type[Era5Cell | IfsCell], cutoff: float) -> Match:
        """Assign a populated place to a single native centre, regardless of population."""
        _, _, latitude, longitude = self.point
        admin1, population = self.details[0], self.details[4]
        if not _in_archive(latitude, longitude):
            return Match(self.point, self.country, self.code, None, None, "outside_archive", admin1, population)
        cell = cell_type.nearest(latitude, longitude)
        distance = cell.distance_km(latitude, longitude)
        status = _match_status(cell, distance, cutoff)
        return Match(self.point, self.country, self.code, cell, distance, status, admin1, population)


def features(path: Path, countries: set[str]) -> Iterator[Feature]:
    """Stream European A and P rows once without extracting the worldwide archive."""
    member = "allCountries.txt" if path.name == ALL_COUNTRIES else "cities500.txt"
    try:
        with (
            ZipFile(path) as archive,
            archive.open(member) as stream,
            TextIOWrapper(stream, encoding="utf-8") as handle,
        ):
            for row in _records(handle):
                if row[6] not in {"A", "P"} or row[8] not in countries:
                    continue
                if len(row) < _FIELD_COUNT:
                    if path.name == ALL_COUNTRIES:
                        msg = f"Incomplete allCountries record for GeoNames ID {row[0]!r}."
                        raise ValueError(msg)
                    # Preserve the shorter cities500 fixture format accepted by v1.
                    row.extend([""] * (_FIELD_COUNT - len(row)))
                point = (row[0], row[1], float(row[4]), float(row[5]))
                yield Feature(point, row[8], row[6], row[7], tuple(row[_DETAIL_START:_FIELD_COUNT]))
    except (BadZipFile, KeyError) as exc:
        msg = f"Expected a GeoNames {path.name} containing {member}."
        raise ValueError(msg) from exc


def matches(path: Path, countries: set[str], cutoff: float, model: str) -> Iterator[Match]:
    """Yield the full matching evidence, including out-of-bounds places."""
    cell_type = grid_cell_type(model)
    for feature in features(path, countries):
        if feature.category == "P":
            yield feature.match(cell_type, cutoff)
