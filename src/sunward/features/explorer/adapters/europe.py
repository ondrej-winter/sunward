"""Publish a reusable European town catalogue independently of weather."""

from __future__ import annotations

import csv
import fcntl
import json
import os
from collections import Counter
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import httpx

from sunward.features.climate.adapters.geonames import (
    ALL_COUNTRIES,
    ARCHIVE_BOUNDS,
    CITIES500,
    DETAIL_COLUMNS,
    EVIDENCE_COLUMNS,
    IFS_CUTOFF_KM,
    digest,
    european_codes,
    features,
    source_archive,
)
from sunward.features.climate.adapters.shortlist import COLUMNS
from sunward.features.climate.domain import IFS_MODEL, Location
from sunward.features.climate.grid import IFS_GRID, IfsCell
from sunward.features.explorer.adapters.catalogue import FULL_VERSION, manifest

if TYPE_CHECKING:
    from collections.abc import Generator
    from datetime import date
    from io import TextIOWrapper

DATASET = "ifs-europe"
_SOURCE = "https://download.geonames.org/export/dump/"
_BACKUP = "catalogue-europe-cities500"
_PREVIOUS = "catalogue-europe-previous"


def _inputs(directory: Path, local: Path | None, archive: str) -> None:
    inputs = (archive, "countryInfo.txt")
    if local is not None:
        for name in inputs:
            copyfile(local / name, directory / name)
        return
    try:
        with httpx.Client(timeout=90, follow_redirects=False) as client:
            for name in inputs:
                with client.stream("GET", _SOURCE + name) as response:
                    response.raise_for_status()
                    with (directory / name).open("wb") as output:
                        for chunk in response.iter_bytes():
                            output.write(chunk)
    except httpx.HTTPError as exc:
        msg = f"Cannot download GeoNames inputs. Retry or use catalogue build --geonames for an offline build. {exc}"
        raise ValueError(msg) from exc


def _check_identity(location: Location, seen: set[str]) -> None:
    if location.location_id in seen:
        msg = f"Duplicate GeoNames ID {location.location_id!r}."
        raise ValueError(msg)
    seen.add(location.location_id)


def _export(directory: Path, archive: str) -> dict[str, object]:
    cities, info = directory / archive, directory / "countryInfo.txt"
    complete = archive == ALL_COUNTRIES
    countries = european_codes(info)
    seen: set[str] = set()
    centres: dict[str, tuple[float, float]] = {}
    counts: Counter[str] = Counter()
    unmatched: Counter[str] = Counter()
    divisions: Counter[str] = Counter()
    exports = ["evidence.csv", "towns.csv", "cells.csv"]
    with ExitStack() as stack:

        def output(name: str) -> TextIOWrapper:
            return stack.enter_context((directory / name).open("w", newline="", encoding="utf-8"))

        records, shortlist = csv.writer(output("evidence.csv")), csv.writer(output("towns.csv"))
        records.writerow((*EVIDENCE_COLUMNS, *(DETAIL_COLUMNS if complete else ("admin1_code", "population"))))
        shortlist.writerow(COLUMNS)
        administrative = None
        if complete:
            exports.append("administrative.csv")
            administrative = csv.writer(output("administrative.csv"))
            administrative.writerow((*COLUMNS, "country_code", "feature_code", *DETAIL_COLUMNS))
        for feature in features(cities, countries):
            _check_identity(Location(*feature.point), seen)
            if feature.category == "A":
                if administrative:
                    administrative.writerow((*feature.point, feature.country, feature.code, *feature.details))
                    divisions[feature.code] += 1
                continue
            match = feature.match(IfsCell, IFS_CUTOFF_KM)
            key = match.cell.cell_id if match.cell else ""
            fields = feature.details if complete else (match.admin1, match.population)
            records.writerow((*match.point, match.country, match.feature, key, match.distance, match.status, *fields))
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
    report: dict[str, object] = {
        "version": FULL_VERSION if complete else 1,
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
        "exports": {name: digest(directory / name) for name in exports},
    }
    if complete:
        report.update(
            archive=archive,
            administrative_features=divisions.total(),
            administrative_by_code=dict(sorted(divisions.items())),
        )
    return report


def _reuse(root: Path, saved: dict[str, object], local: Path | None, catalogue_date: date | None) -> dict[str, object]:
    if local is not None:
        archive = source_archive(local)
        if archive.name != saved.get("archive", CITIES500) or (
            saved["cities_sha256"],
            saved["country_info_sha256"],
        ) != (digest(archive), digest(local / "countryInfo.txt")):
            msg = "A different catalogue already exists. Use --upgrade for cities500 or choose another --cache-dir."
            raise ValueError(msg)
    if catalogue_date and catalogue_date.isoformat() != saved["date"]:
        msg = "A different catalogue date already exists. Choose a separate --cache-dir."
        raise ValueError(msg)
    if saved["max_distance_km"] == IFS_CUTOFF_KM:
        return saved
    return _upgrade_cutoff(root, saved)


@contextmanager
def _writer(cache: Path) -> Generator[None]:
    """Serialize catalogue publishers without locking the weather dataset."""
    cache.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(cache, os.O_RDONLY)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            msg = "A catalogue build or refresh is already running."
            raise ValueError(msg) from exc
        yield
    finally:
        os.close(descriptor)


def build(
    root: Path, local: Path | None = None, catalogue_date: date | None = None, *, upgrade: bool = False
) -> dict[str, object]:
    """Reuse the checked snapshot unless explicitly upgrading a legacy catalogue."""
    archive = source_archive(local).name if local else ALL_COUNTRIES
    if upgrade and archive != ALL_COUNTRIES:
        msg = "Upgrading requires allCountries.zip and countryInfo.txt."
        raise ValueError(msg)
    with _writer(root.parent):
        if root.exists():
            saved = manifest(root, for_build=True)
            if not upgrade or saved["version"] != 1:
                return _reuse(root, saved, local, catalogue_date)
        return _publish(root, archive, local, catalogue_date, backup=root.with_name(_BACKUP))


def refresh(root: Path) -> dict[str, object]:
    """Fetch current allCountries and countryInfo, preserving one previous snapshot."""
    with _writer(root.parent):
        saved = manifest(root, for_build=True) if root.exists() else None
        backup = _BACKUP if saved and saved["version"] == 1 else _PREVIOUS
        return _publish(root, ALL_COUNTRIES, None, None, backup=root.with_name(backup))


def _publish(
    root: Path, archive: str, local: Path | None, catalogue_date: date | None, *, backup: Path
) -> dict[str, object]:
    if root.exists() and (backup.exists() or backup.is_symlink()):
        if backup.name == _BACKUP:
            msg = f"Backup already exists at {backup}. Move it before upgrading."
            raise ValueError(msg)
        _check_previous(backup)
    with TemporaryDirectory(dir=root.parent) as stage:
        directory = Path(stage) / "new"
        directory.mkdir()
        _inputs(directory, local, archive)
        downloaded = datetime.now(UTC) if local is None else None
        report = _export(directory, archive)
        if downloaded:
            report["downloaded_at"] = downloaded.isoformat()
            report["date"] = downloaded.date().isoformat()
        else:
            report["date"] = catalogue_date.isoformat() if catalogue_date else "unspecified"
        (directory / "scope.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        manifest(directory)
        _install(directory, root, backup)
    return report


def _install(directory: Path, root: Path, backup: Path) -> None:
    """Keep both earlier snapshots recoverable until the new one is in place."""
    if not root.exists():
        directory.rename(root)
        return
    retired = directory.parent / "retired"
    if backup.exists():
        backup.rename(retired)
    try:
        root.rename(backup)
        directory.rename(root)
    finally:
        if not root.exists():
            backup.rename(root)
        if retired.exists() and not backup.exists():
            retired.rename(backup)


def _check_previous(backup: Path) -> None:
    """Only rotate a managed allCountries backup with no extra files."""
    names = {
        ALL_COUNTRIES,
        "countryInfo.txt",
        "scope.json",
        "towns.csv",
        "cells.csv",
        "administrative.csv",
        "evidence.csv",
    }
    if (
        backup.is_symlink()
        or not backup.is_dir()
        or {p.name for p in backup.iterdir()} != names
        or any((backup / name).is_symlink() or not (backup / name).is_file() for name in names)
        or manifest(backup)["version"] != FULL_VERSION
    ):
        msg = f"Unexpected files in {backup}. Move it before refreshing."
        raise ValueError(msg)


def _upgrade_cutoff(root: Path, saved: dict[str, object]) -> dict[str, object]:
    """Rebuild offline and replace only the manifest when all exports are identical."""
    with TemporaryDirectory(dir=root.parent) as stage:
        directory = Path(stage)
        _inputs(directory, root, CITIES500)
        rebuilt = _export(directory, CITIES500)
        if any(rebuilt[key] != saved[key] for key in ("cities_sha256", "country_info_sha256", "exports")):
            msg = "The 9 km rebuild differs from the saved snapshot. Build in a new --cache-dir."
            raise ValueError(msg)
        rebuilt["date"] = saved["date"]
        scope = directory / "scope.json"
        scope.write_text(json.dumps(rebuilt, indent=2) + "\n", encoding="utf-8")
        scope.replace(root / "scope.json")
    return rebuilt
