"""Read a dated full European catalogue or the original restricted evidence."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from functools import cached_property
from math import isfinite
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.geonames import (
    ARCHIVE_BOUNDS,
    EVIDENCE_COLUMNS,
    IFS_CUTOFF_KM,
    digest,
    european_codes,
    matches,
)
from sunward.features.climate.domain import IFS_MODEL, Location
from sunward.features.climate.grid import IFS_GRID, IfsCell
from sunward.features.explorer.domain import Town

if TYPE_CHECKING:
    from pathlib import Path

EUROPE = "catalogue-europe"
DECEMBER_CUTOFF_KM = 25.0
COUNTRY_HASH = "79f8f59ea01cbb40438bf1856dd6c2ff201f03f8fc72d0530b2646aaf603ef04"
STUDY_HASH = "6083a3621e21cfbfaddcae58afdbca580d363a2e87aee452c83438c815a988aa"


@dataclass
class Catalogue:
    """Hold only a single revision in memory."""

    towns: list[Town]
    metadata: dict[str, object]

    def __post_init__(self) -> None:
        ids = set()
        for town in self.towns:
            Location(town.id, town.name, town.latitude, town.longitude)
            if town.id in ids:
                msg = f"Duplicate town ID {town.id!r} in the catalogue."
                raise ValueError(msg)
            ids.add(town.id)
            if town.distance is not None and (not isfinite(town.distance) or town.distance < 0):
                msg = "Invalid catalogue distance."
                raise ValueError(msg)

    @cached_property
    def countries(self) -> list[str]:
        """List the countries represented in this catalogue."""
        return sorted({town.country for town in self.towns})


def full(directory: Path, vintage: str, *, cutoff: float = IFS_CUTOFF_KM) -> Catalogue:
    """Match populated places including temporarily excluded countries."""
    cities = directory / "cities500.zip"
    info = directory / "countryInfo.txt"
    fingerprint = digest(cities)
    country_hash = digest(info)
    towns = [
        Town(
            m.point[0],
            m.point[1],
            m.country,
            m.cell.cell_id if m.cell else "",
            m.point[2],
            m.point[3],
            m.feature,
            m.distance,
            m.status,
        )
        for m in matches(cities, european_codes(info), cutoff, IFS_MODEL)
    ]
    metadata = {
        "cities": fingerprint,
        "countries": country_hash,
        "date": "2026-12-16" if fingerprint == STUDY_HASH and country_hash == COUNTRY_HASH else vintage,
        "bounds": ARCHIVE_BOUNDS,
        "cutoff": cutoff,
        "grid": IFS_GRID,
        "restricted": False,
    }
    return Catalogue(towns, metadata)


def manifest(root: Path, *, for_build: bool = False) -> dict[str, object]:
    """Check the compiled catalogue before using it for offline work or downloads."""
    if not (root / "scope.json").is_file():
        msg = "Missing European catalogue. Run sunward catalogue build with the same --cache-dir."
        raise ValueError(msg)
    data = json.loads((root / "scope.json").read_text(encoding="utf-8"))
    expected = {
        "version": 1,
        "grid": IFS_GRID,
        "model": IFS_MODEL,
        "archive_bounds": list(ARCHIVE_BOUNDS),
    }
    if (
        not isinstance(data, dict)
        or any(data.get(k) != v for k, v in expected.items())
        or not all(isinstance(data.get(k), str) for k in ("date", "cities_sha256", "country_info_sha256"))
        or data.get("exports") != {name: digest(root / name) for name in ("evidence.csv", "towns.csv", "cells.csv")}
    ):
        msg = "Invalid European catalogue or modified exports. Restore it or build in a new --cache-dir."
        raise ValueError(msg)
    if data.get("max_distance_km") == DECEMBER_CUTOFF_KM:
        if not for_build:
            msg = "Run sunward catalogue build to update this European catalogue to the 9 km IFS cutoff."
            raise ValueError(msg)
    elif data.get("max_distance_km") != IFS_CUTOFF_KM:
        msg = "Unsupported European catalogue distance cutoff."
        raise ValueError(msg)
    return data


def evidence(root: Path) -> Catalogue:
    """Load a compiled European catalogue or the original restricted December export."""
    europe = root.name == EUROPE
    cutoff = IFS_CUTOFF_KM if europe else DECEMBER_CUTOFF_KM
    scope = root / "scope.json"
    hashes = manifest(root) if europe else json.loads(scope.read_text()) if scope.exists() else {}
    try:
        with (root / "evidence.csv").open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            names = reader.fieldnames or []
            if not set(EVIDENCE_COLUMNS) <= set(names) or len(names) != len(set(names)):
                msg = "Missing or duplicate town evidence columns."
                raise ValueError(msg)
            towns = [_town(row, cutoff) for row in reader]
    except csv.Error as exc:
        msg = "Invalid town evidence CSV."
        raise ValueError(msg) from exc
    expected = {"model": IFS_MODEL, "archive_bounds": list(ARCHIVE_BOUNDS), "max_distance_km": cutoff}
    if not isinstance(hashes, dict) or any(hashes.get(k, v) != v for k, v in expected.items()):
        msg = "The catalogue scope is incompatible with the December study."
        raise ValueError(msg)
    pinned = hashes.get("cities_sha256") == STUDY_HASH and hashes.get("country_info_sha256") == COUNTRY_HASH
    return Catalogue(
        towns,
        {
            "cities": hashes.get("cities_sha256"),
            "countries": hashes.get("country_info_sha256"),
            "date": "2026-12-16" if pinned else hashes.get("date", "unspecified"),
            "bounds": ARCHIVE_BOUNDS,
            "cutoff": cutoff,
            "grid": IFS_GRID,
            "restricted": not europe,
        },
    )


def _town(row: dict[str, str], cutoff: float) -> Town:
    if None in row or any(row[key] is None for key in EVIDENCE_COLUMNS):
        msg = "Incomplete town evidence row."
        raise ValueError(msg)
    town = Town(
        row["location_id"],
        row["name"],
        row["country_code"],
        row["cell_id"],
        float(row["latitude"]),
        float(row["longitude"]),
        row["feature_code"],
        float(row["distance_km"]) if row["distance_km"] else None,
        row["status"],
    )
    if town.status == "matched" and (
        town.cell != IfsCell.nearest(town.latitude, town.longitude).cell_id
        or town.distance is None
        or town.distance > cutoff
    ):
        msg = f"Inconsistent cell assignment for town {town.id!r}."
        raise ValueError(msg)
    return town
