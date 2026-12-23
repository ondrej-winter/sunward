"""Read a dated full European catalogue or the original restricted evidence."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.geonames import ARCHIVE_BOUNDS, digest, european_codes, matches
from sunward.features.climate.domain import IFS_MODEL
from sunward.features.climate.grid import IFS_GRID
from sunward.features.explorer.domain import Town

if TYPE_CHECKING:
    from pathlib import Path

CUTOFF = 25.0
COUNTRY_HASH = "79f8f59ea01cbb40438bf1856dd6c2ff201f03f8fc72d0530b2646aaf603ef04"
STUDY_HASH = "6083a3621e21cfbfaddcae58afdbca580d363a2e87aee452c83438c815a988aa"


@dataclass
class Catalogue:
    """Hold only a single revision in memory."""

    towns: list[Town]
    metadata: dict[str, object]

    @cached_property
    def countries(self) -> list[str]:
        """List the countries represented in this catalogue."""
        return sorted({town.country for town in self.towns})


def full(directory: Path, vintage: str) -> Catalogue:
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
        for m in matches(cities, european_codes(info), CUTOFF, IFS_MODEL)
    ]
    metadata = {
        "cities": fingerprint,
        "countries": country_hash,
        "date": "2026-12-16" if fingerprint == STUDY_HASH and country_hash == COUNTRY_HASH else vintage,
        "bounds": ARCHIVE_BOUNDS,
        "cutoff": CUTOFF,
        "grid": IFS_GRID,
        "restricted": False,
    }
    return Catalogue(towns, metadata)


def evidence(root: Path) -> Catalogue:
    """Use the December export when raw inputs are unavailable."""
    with (root / "evidence.csv").open(encoding="utf-8", newline="") as stream:
        towns = [
            Town(
                r["location_id"],
                r["name"],
                r["country_code"],
                r["cell_id"],
                float(r["latitude"]),
                float(r["longitude"]),
                r["feature_code"],
                float(r["distance_km"]) if r["distance_km"] else None,
                r["status"],
            )
            for r in csv.DictReader(stream)
        ]
    scope = root / "scope.json"
    hashes = json.loads(scope.read_text()) if scope.exists() else {}
    return Catalogue(
        towns,
        {
            "cities": hashes.get("cities_sha256"),
            "countries": hashes.get("country_info_sha256"),
            "date": "2026-12-16",
            "bounds": ARCHIVE_BOUNDS,
            "cutoff": CUTOFF,
            "grid": IFS_GRID,
            "restricted": True,
        },
    )
