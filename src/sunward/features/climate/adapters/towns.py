"""Join candidate towns to ranked native cells and verify the resulting shortlist."""

from __future__ import annotations

import csv
import json
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.shortlist import COLUMNS, check_exports, read_shortlist
from sunward.features.climate.domain import IFS_MODEL, MODEL, Period, parse_date
from sunward.features.climate.grid import grid_cell_type

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from sunward.features.climate.domain import Location
    from sunward.features.climate.grid import Era5Cell, IfsCell

_RANK_SCOPE = ("dataset", "archive_revision", "model", "window_start", "window_end", "period", "ranking")
_RANK_METADATA = (*_RANK_SCOPE, "archive_sources")
COORDINATE_PAIR_SIZE = 2


@dataclass(frozen=True)
class TownSelection:
    """Explicit selection settings for a ranked-cell shortlist."""

    end_year: int
    window_years: int
    period: str
    max_rank: int
    max_distance_km: float
    verify_with: Path | None = None

    def __post_init__(self) -> None:
        if self.max_rank < 1 or not isfinite(self.max_distance_km) or self.max_distance_km <= 0:
            msg = "Select a positive rank limit and a finite positive distance cutoff."
            raise ValueError(msg)


@contextmanager
def _read_csv(path: Path, columns: tuple[str, ...]) -> Generator[csv.DictReader]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            names = reader.fieldnames or []
            if len(names) != len(set(names)) or not set(columns) <= set(names):
                msg = f"{path}: duplicate or missing required CSV columns."
                raise ValueError(msg)
            yield reader
    except (OSError, csv.Error) as exc:
        msg = f"Could not read {path}: {exc}"
        raise ValueError(msg) from exc


def _check_row(path: Path, row: dict[str, str], columns: tuple[str, ...]) -> None:
    if None in row or any(row[column] is None for column in columns):
        msg = f"{path}: invalid CSV row."
        raise ValueError(msg)


def _ranked_cells(path: Path, selection: TownSelection) -> dict[str, dict[str, str]]:
    columns = ("location_id", "window_years", "metric", "rank", "value", "returned_grid_cells", *_RANK_METADATA)
    window_end = date(selection.end_year, 12, 31).isoformat()
    result: dict[str, dict[str, str]] = {}
    with _read_csv(path, columns) as rows:
        for row in rows:
            _check_row(path, row, columns)
            if (row["window_end"], row["window_years"], row["period"], row["metric"]) != (
                window_end,
                str(selection.window_years),
                selection.period,
                row["ranking"].replace("-", "_"),
            ):
                continue
            if row["location_id"] in result:
                msg = f"{path}: repeated ranking for {row['location_id']}."
                raise ValueError(msg)
            if row["rank"] and (int(row["rank"]) < 1 or not isfinite(float(row["value"]))):
                msg = f"{path}: invalid rank or score for {row['location_id']}."
                raise ValueError(msg)
            result[row["location_id"]] = row
    if not result:
        msg = f"{path}: no ranking for the selected window and period."
        raise ValueError(msg)
    if len({tuple(row[key] for key in _RANK_SCOPE) for row in result.values()}) != 1:
        msg = f"{path}: the selected rows mix ranking provenance."
        raise ValueError(msg)
    return result


def _returned_ids(row: dict[str, str], model: str) -> list[str]:
    coordinates = json.loads(row["returned_grid_cells"])
    if not isinstance(coordinates, list):
        msg = "Expected a list of returned grid coordinates."
        raise ValueError(msg)  # noqa: TRY004 - the CSV value is invalid
    identities = set()
    cell_type = grid_cell_type(model)
    for pair in coordinates:
        if (
            not isinstance(pair, list)
            or len(pair) != COORDINATE_PAIR_SIZE
            or not all(type(value) in {int, float} for value in pair)
        ):
            msg = "Invalid returned grid coordinates."
            raise ValueError(msg)
        cell = cell_type.nearest(*pair)
        if not cell.matches_centre(*pair):
            msg = "Returned grid coordinates are not a native centre for the model."
            raise ValueError(msg)
        identities.add(cell.cell_id)
    return sorted(identities)


def _observed_towns(path: Path | None) -> dict[str, dict[str, str]] | None:
    if path is None:
        return None
    columns = (
        "location_id",
        "dataset",
        "start_date",
        "end_date",
        "returned_grid_cells",
        "requested_latitude",
        "requested_longitude",
        "expected_days",
        "missing_days",
        "missing_input_days",
    )
    with _read_csv(path, columns) as records:
        rows = list(records)
    for row in rows:
        _check_row(path, row, columns)
        period = Period(parse_date(row["start_date"]), parse_date(row["end_date"]))
        missing = int(row["missing_days"])
        incomplete = int(row["missing_input_days"])
        if (
            int(row["expected_days"]) != period.days
            or not 0 <= missing <= period.days
            or not 0 <= incomplete <= period.days - missing
        ):
            msg = f"{path}: inconsistent verification coverage for {row['location_id']}."
            raise ValueError(msg)
    observed = {row["location_id"]: row for row in rows}
    if len(observed) != len(rows) or len({(row["dataset"], row["start_date"], row["end_date"]) for row in rows}) > 1:
        msg = f"{path}: expected one comparison period and one row per town."
        raise ValueError(msg)
    return observed


def _rank_status(cell: Era5Cell | IfsCell, row: dict[str, str], distance: float, selection: TownSelection) -> str:
    if distance > selection.max_distance_km:
        return "distance_cutoff"
    if not row.get("rank"):
        return "cell_not_ranked"
    if _returned_ids(row, row["model"]) != [cell.cell_id]:
        return "ranked_cell_mismatch"
    if int(row["rank"]) > selection.max_rank:
        return "rank_cutoff"
    return "provisional"


def _archive_mismatch(rank: dict[str, str], observation: dict[str, str]) -> str | None:
    if (observation.get("model") or MODEL) != rank["model"]:
        return "verification_model_mismatch"
    if rank["model"] != IFS_MODEL:
        return None
    sources = json.loads(rank["archive_sources"])
    if (
        not isinstance(sources, list)
        or len(sources) != 1
        or not isinstance(sources[0], str)
        or not sources[0].strip()
        or json.loads(observation.get("archive_sources") or "[]") != sources
    ):
        return "verification_source_mismatch"
    if not rank["archive_revision"] or observation.get("archive_revision") != rank["archive_revision"]:
        return "verification_revision_mismatch"
    return None


def _verify_town(
    town: Location, cell: Era5Cell | IfsCell, observation: dict[str, str], observed_ids: list[str], rank: dict[str, str]
) -> str:
    if not observed_ids:
        return "missing_observations"
    if mismatch := _archive_mismatch(rank, observation):
        return mismatch
    requested = float(observation["requested_latitude"]), float(observation["requested_longitude"])
    if requested != (town.latitude, town.longitude):
        return "requested_coordinates_mismatch"
    if observed_ids != [cell.cell_id]:
        return "returned_cell_mismatch"
    if int(observation["missing_days"]) or int(observation["missing_input_days"]):
        return "incomplete_coverage"
    return "verified"


def export_town_shortlist(
    towns_path: Path,
    rankings_path: Path,
    selection: TownSelection,
    *,
    shortlist: Path,
    evidence: Path,
) -> dict[str, int]:
    """Export a ranked shortlist and matching evidence for every candidate town."""
    check_exports((towns_path, rankings_path, selection.verify_with), shortlist, evidence)
    towns = read_shortlist(towns_path)
    ranked = _ranked_cells(rankings_path, selection)
    observed = _observed_towns(selection.verify_with)
    model = next(iter(ranked.values()))["model"]
    results = [_match(town, ranked, selection, observed, model) for town in towns]
    included = [row for row in results if _is_included(row)]
    included.sort(key=lambda row: (int(str(row["cell_rank"])), str(row["cell_id"]), str(row["location_id"])))
    shared = Counter(row["cell_id"] for row in included)
    for row in results:
        row["shared_grid"] = "yes" if _is_included(row) and shared[row["cell_id"]] > 1 else "no"
    _write_csv(shortlist, COLUMNS, [{column: row[column] for column in COLUMNS} for row in included])
    _write_csv(evidence, tuple(results[0]), results)
    return dict(Counter(str(row["status"]) for row in results))


def _is_included(row: dict[str, object]) -> bool:
    return row["status"] in {"provisional", "verified"}


def _match(
    town: Location,
    ranked: dict[str, dict[str, str]],
    selection: TownSelection,
    observed: dict[str, dict[str, str]] | None,
    model: str,
) -> dict[str, object]:
    cell = grid_cell_type(model).nearest(town.latitude, town.longitude)
    rank = ranked.get(cell.cell_id, {})
    distance = cell.distance_km(town.latitude, town.longitude)
    status = _rank_status(cell, rank, distance, selection)
    observation = observed.get(town.location_id, {}) if observed is not None else {}
    observed_ids = _returned_ids(observation, observation.get("model") or MODEL) if observation else []
    if status == "provisional" and observed is not None:
        status = _verify_town(town, cell, observation, observed_ids, rank)
    evidence: dict[str, object] = {
        "location_id": town.location_id,
        "name": town.name,
        "latitude": town.latitude,
        "longitude": town.longitude,
        "cell_id": cell.cell_id,
        "cell_rank": rank.get("rank", ""),
        "cell_score": rank.get("value", ""),
        "distance_km": round(distance, 3),
        "status": status,
        "observed_cell_ids": json.dumps(observed_ids) if observation else "",
        "verification_dataset": observation.get("dataset", ""),
        "verification_start": observation.get("start_date", ""),
        "verification_end": observation.get("end_date", ""),
        "verification_expected_days": observation.get("expected_days", ""),
        "verification_missing_days": observation.get("missing_days", ""),
        "verification_missing_input_days": observation.get("missing_input_days", ""),
        **{key: rank.get(key, "") for key in _RANK_METADATA},
    }
    if model == IFS_MODEL:
        evidence.update(
            verification_archive_sources=observation.get("archive_sources", ""),
            verification_archive_revision=observation.get("archive_revision", ""),
        )
    return evidence


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
