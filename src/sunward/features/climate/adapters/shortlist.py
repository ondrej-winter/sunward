"""Read the user-selected CSV shortlist."""

from __future__ import annotations

import csv
from typing import TYPE_CHECKING

from sunward.features.climate.domain import Location

if TYPE_CHECKING:
    from pathlib import Path

COLUMNS = ("location_id", "name", "latitude", "longitude")


def read_shortlist(path: Path) -> list[Location]:
    """Validate every row and reject duplicate identities before retrieval."""
    locations: dict[str, Location] = {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            names = reader.fieldnames or []
            if len(names) != len(COLUMNS) or set(names) != set(COLUMNS):
                msg = f"{path}: expected CSV columns {', '.join(COLUMNS)}."
                raise ValueError(msg)
            for record in reader:
                location = _parse_row(record, reader.line_num)
                if location.location_id in locations:
                    msg = f"Duplicate location ID {location.location_id!r} on CSV line {reader.line_num}."
                    raise ValueError(msg)
                locations[location.location_id] = location
    except (OSError, csv.Error) as exc:
        msg = f"Could not read shortlist {path}: {exc}"
        raise ValueError(msg) from exc
    if not locations:
        msg = f"The shortlist {path} is empty."
        raise ValueError(msg)
    return list(locations.values())


def _parse_row(record: dict[str, str], line: int) -> Location:
    if None in record or any(record[name] is None for name in COLUMNS):
        msg = f"CSV line {line}: expected four CSV values."
        raise ValueError(msg)
    try:
        return Location(
            record["location_id"].strip(),
            record["name"].strip(),
            float(record["latitude"]),
            float(record["longitude"]),
        )
    except ValueError as exc:
        msg = f"CSV line {line}: {exc}"
        raise ValueError(msg) from exc


def check_exports(inputs: tuple[Path | None, ...], *outputs: Path) -> None:
    """Reject collisions, including links, before opening any output for writing."""
    previous = [path for path in inputs if path is not None]
    for output in outputs:
        if any(
            output.resolve() == path.resolve() or (output.exists() and path.exists() and output.samefile(path))
            for path in previous
        ):
            msg = "Use distinct output files that do not overwrite the inputs."
            raise ValueError(msg)
        previous.append(output)
