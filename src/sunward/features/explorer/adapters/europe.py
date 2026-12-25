"""Publish a reusable European town catalogue independently of weather."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import httpx

from sunward.features.climate.adapters.geonames import (
    ARCHIVE_BOUNDS,
    EVIDENCE_COLUMNS,
    IFS_CUTOFF_KM,
    digest,
    european_codes,
    matches,
)
from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.domain import IFS_MODEL, Location
from sunward.features.climate.grid import IFS_GRID
from sunward.features.explorer.adapters.catalogue import EUROPE, manifest

DATASET = "ifs-europe"
_SOURCE = "https://download.geonames.org/export/dump/"
_INPUTS = ("cities500.zip", "countryInfo.txt")


def _inputs(directory: Path, local: Path | None) -> None:
    if local is not None:
        for name in _INPUTS:
            copyfile(local / name, directory / name)
        return
    try:
        with httpx.Client(timeout=90, follow_redirects=False) as client:
            for name in _INPUTS:
                with client.stream("GET", _SOURCE + name) as response:
                    response.raise_for_status()
                    with (directory / name).open("wb") as output:
                        for chunk in response.iter_bytes():
                            output.write(chunk)
    except httpx.HTTPError as exc:
        msg = f"Cannot download GeoNames inputs. Retry or use --geonames with local files. {exc}"
        raise ValueError(msg) from exc


def _export(directory: Path) -> dict[str, object]:
    cities, info = (directory / name for name in _INPUTS)
    countries = european_codes(info)
    seen: set[str] = set()
    centres: dict[str, tuple[float, float]] = {}
    counts: Counter[str] = Counter()
    unmatched: Counter[str] = Counter()
    with (
        (directory / "evidence.csv").open("w", newline="", encoding="utf-8") as evidence,
        (directory / "towns.csv").open("w", newline="", encoding="utf-8") as towns,
    ):
        records, shortlist = csv.writer(evidence), csv.writer(towns)
        records.writerow((*EVIDENCE_COLUMNS, "admin1_code", "population"))
        shortlist.writerow(COLUMNS)
        for match in matches(cities, countries, IFS_CUTOFF_KM, IFS_MODEL):
            location = Location(*match.point)
            if location.location_id in seen:
                msg = f"Duplicate GeoNames ID {location.location_id!r}."
                raise ValueError(msg)
            seen.add(location.location_id)
            key = match.cell.cell_id if match.cell else ""
            records.writerow(
                (
                    *match.point,
                    match.country,
                    match.feature,
                    key,
                    match.distance,
                    match.status,
                    match.admin1,
                    match.population,
                )
            )
            if match.cell and match.status == "matched":
                shortlist.writerow(match.point)
                centres[key] = match.cell.centre
                counts[match.country] += 1
            else:
                unmatched[match.status] += 1
    if not centres:
        msg = "No European populated places matched the IFS archive. Check the GeoNames inputs."
        raise ValueError(msg)
    with (directory / "cells.csv").open("w", newline="", encoding="utf-8") as cells:
        writer = csv.writer(cells)
        writer.writerow(COLUMNS)
        for key, point in sorted(centres.items()):
            writer.writerow((key, key, *point))
    return {
        "version": 1,
        "source": _SOURCE,
        "attribution": "GeoNames (CC BY 4.0)",
        "cities_sha256": digest(cities),
        "country_info_sha256": digest(info),
        "model": IFS_MODEL,
        "grid": IFS_GRID,
        "archive_bounds": ARCHIVE_BOUNDS,
        "max_distance_km": IFS_CUTOFF_KM,
        "matched_towns": counts.total(),
        "candidate_cells": len(centres),
        "towns_by_country": dict(sorted(counts.items())),
        "unmatched_towns": unmatched,
        "exports": {name: digest(directory / name) for name in ("evidence.csv", "towns.csv", "cells.csv")},
    }


def build(cache: Path, local: Path | None, vintage: str | None) -> dict[str, object]:
    """Publish a complete snapshot once. Repeating a build never refreshes it silently."""
    root = cache / EUROPE
    if root.exists():
        saved = manifest(root, for_build=True)
        if (
            local is not None
            and (saved["cities_sha256"], saved["country_info_sha256"])
            != tuple(digest(local / name) for name in _INPUTS)
        ) or (vintage and vintage != saved["date"]):
            msg = "A different catalogue already exists. Choose a separate --cache-dir."
            raise ValueError(msg)
        if saved["max_distance_km"] == IFS_CUTOFF_KM:
            return saved
        return _upgrade(root, saved)
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as stage:
        directory = Path(stage)
        _inputs(directory, local)
        report = _export(directory)
        report["date"] = (vintage or "unspecified") if local else datetime.now(UTC).date().isoformat()
        (directory / "scope.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        directory.rename(root)
    return report


def _upgrade(root: Path, saved: dict[str, object]) -> dict[str, object]:
    """Rebuild offline and replace only the manifest when all exports are identical."""
    with TemporaryDirectory(dir=root.parent) as stage:
        directory = Path(stage)
        _inputs(directory, root)
        rebuilt = _export(directory)
        if any(rebuilt[key] != saved[key] for key in ("cities_sha256", "country_info_sha256", "exports")):
            msg = "The 9 km rebuild differs from the saved snapshot. Build in a new --cache-dir."
            raise ValueError(msg)
        rebuilt["date"] = saved["date"]
        scope = directory / "scope.json"
        scope.write_text(json.dumps(rebuilt, indent=2) + "\n", encoding="utf-8")
        scope.replace(root / "scope.json")
    return rebuilt
