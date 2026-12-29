"""Persist complete per-location Parquet files with atomic replacement."""

from __future__ import annotations

import fcntl
import json
from contextlib import contextmanager
from hashlib import sha256
from itertools import batched
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

import duckdb

from sunward.diagnostics import failure_stage
from sunward.features.climate.application import CacheProvenanceConflictError
from sunward.features.climate.domain import IFS_MODEL, MODEL, UNITS
from sunward.features.climate.grid import ERA5_GRID, IFS_GRID

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from sunward.features.climate.domain import ArchiveResult, Location, Period

SCHEMA = """
CREATE TABLE observations (
    dataset VARCHAR, location_id VARCHAR, name VARCHAR, date DATE,
    source VARCHAR, model VARCHAR, utc_offset_seconds INTEGER,
    requested_latitude DOUBLE, requested_longitude DOUBLE,
    returned_latitude DOUBLE, returned_longitude DOUBLE, units JSON,
    sunshine_duration DOUBLE, daylight_duration DOUBLE,
    temperature_2m_mean DOUBLE, temperature_2m_min DOUBLE,
    temperature_2m_max DOUBLE, precipitation_sum DOUBLE,
    PRIMARY KEY (dataset, location_id, date)
)
"""
_UPSERT_COLUMNS = ", ".join(["unnest(?)"] * 18)
UPSERT = f"INSERT OR REPLACE INTO observations SELECT {_UPSERT_COLUMNS}"
_OVERLAPPING_ROWS = f"""
SELECT date, source, model, utc_offset_seconds, returned_latitude, returned_longitude, units, {", ".join(UNITS)}
FROM observations WHERE date IN (SELECT unnest(?::DATE[]))
ORDER BY date
"""  # noqa: S608
_COORDINATE_CONFLICT = """
WITH shortlist AS (
    SELECT unnest(?::VARCHAR[]) AS location_id, unnest(?::DOUBLE[]) AS latitude, unnest(?::DOUBLE[]) AS longitude
)
SELECT shortlist.location_id
FROM shortlist JOIN observations USING (location_id)
WHERE dataset = ? AND CASE WHEN ? THEN
    requested_latitude::FLOAT IS DISTINCT FROM latitude::FLOAT OR
    requested_longitude::FLOAT IS DISTINCT FROM longitude::FLOAT
ELSE
    requested_latitude IS DISTINCT FROM latitude OR requested_longitude IS DISTINCT FROM longitude
END
LIMIT 1
"""
_COMPLETE_LOCATIONS = f"""
SELECT location_id FROM read_parquet(?)
WHERE dataset = ? AND date BETWEEN ? AND ? AND {" AND ".join(f"{field} IS NOT NULL" for field in UNITS)}
GROUP BY location_id
HAVING count(DISTINCT date) = ?
"""  # noqa: S608
_COMPLETE_LOCATION_BATCH = 512


class ImportBusyError(ValueError):
    """Another process holds the dataset writer lock."""


class ParquetCache:
    """Store a dataset as one independently replaceable file per location."""

    def __init__(self, root: Path, dataset: str) -> None:
        if not dataset.strip():
            msg = "The dataset ID must be nonempty."
            raise ValueError(msg)
        self.dataset = dataset
        self.directory = root / sha256(dataset.encode()).hexdigest()
        self._grid_marker = self.directory / "grid-archive.json"
        self._town_marker = self.directory / "town-archive.json"
        self._model_marker = self.directory / "model.txt"

    @contextmanager
    def lock_import(self) -> Generator[None]:
        """Keep archive binding and dataset imports exclusive."""
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / ".import.lock").open("a") as lock:
            try:
                with failure_stage("lock"):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                msg = f"An import is already writing dataset {self.dataset!r}."
                raise ImportBusyError(msg) from exc
            yield

    def _identity(self) -> tuple[str, str]:
        """Resolve model and revision together. Only unmarked data defaults to ERA5."""
        grid, town = self._grid_marker.exists(), self._town_marker.exists()
        legacy = self._model_marker.read_text().strip() if self._model_marker.exists() else None
        msg = "Invalid dataset binding. Restore the original archive metadata or select a new --dataset."
        if not grid and not town:
            if legacy is not None and legacy not in (MODEL, IFS_MODEL):
                raise ValueError(msg)
            return legacy or MODEL, ""

        marker = self._grid_marker if grid else self._town_marker
        data = json.loads(marker.read_text())
        if (grid and town) or not isinstance(data, dict):
            raise ValueError(msg)
        revision, source = data.get("archive_revision"), data.get("source")
        if not isinstance(revision, str) or not isinstance(source, str) or not source.strip():
            raise ValueError(msg)
        if grid:
            if not revision.strip() or data.get("grid") not in (ERA5_GRID, IFS_GRID):
                raise ValueError(msg)
            model = IFS_MODEL if data["grid"] == IFS_GRID else MODEL
        else:
            if data.get("model") != IFS_MODEL:
                raise ValueError(msg)
            model = IFS_MODEL
        if legacy is not None and legacy != model:
            raise ValueError(msg)
        return model, revision

    @property
    def archive_revision(self) -> str:
        """Return the recorded revision for this archive dataset."""
        return self._identity()[1]

    @property
    def model(self) -> str:
        """Read the model bound to this dataset, including legacy ERA5 caches."""
        return self._identity()[0]

    def bind_towns(self, source: str, *, model: str, archive_revision: str) -> None:
        """Keep IFS town imports on the same endpoint and archive revision."""
        if self._grid_marker.exists():
            msg = "Use import-grid for this dataset or select another --dataset for towns."
            raise ValueError(msg)
        if self.model != model and (self._model_marker.exists() or self._town_marker.exists() or self.files()):
            msg = "This dataset uses another model. Select a new --dataset."
            raise ValueError(msg)
        if model == IFS_MODEL:
            self._bind_ifs_towns(source, archive_revision)
        elif archive_revision:
            msg = "--archive-revision is supported for IFS town imports."
            raise ValueError(msg)

    def _bind_ifs_towns(self, source: str, archive_revision: str) -> None:
        expected = {"model": IFS_MODEL, "source": source, "archive_revision": archive_revision}
        if self._town_marker.exists():
            if json.loads(self._town_marker.read_text()) != expected:
                msg = "This IFS dataset uses another endpoint or archive revision. Select a new --dataset."
                raise ValueError(msg)
            return
        files = self.files()
        if files:
            if archive_revision:
                msg = "Existing IFS observations have no recorded archive revision. Select a new --dataset."
                raise ValueError(msg)
            with duckdb.connect() as database:
                sources = database.execute("SELECT DISTINCT source FROM read_parquet(?)", [files]).fetchall()
            if sources != [(source,)]:
                msg = "Existing IFS observations use another endpoint or multiple endpoints. Select a new --dataset."
                raise ValueError(msg)
        self._write_marker(self._town_marker, json.dumps(expected) + "\n")

    def bind_grid(self, source: str, archive_revision: str, *, model: str = MODEL) -> None:
        """Pin the endpoint, native grid and archive revision for offline resume."""
        if not archive_revision.strip():
            msg = "Set a nonempty --archive-revision to identify the archive behind the endpoint."
            raise ValueError(msg)
        grid = IFS_GRID if model == IFS_MODEL else ERA5_GRID
        expected = {"source": source, "grid": grid, "archive_revision": archive_revision}
        if self._grid_marker.exists():
            if json.loads(self._grid_marker.read_text()) != expected:
                msg = "This grid dataset belongs to another endpoint, grid or archive revision. Use a new --dataset."
                raise ValueError(msg)
            return
        if self._model_marker.exists() or self._town_marker.exists() or self.files():
            msg = "Use a separate --dataset for grid cells."
            raise ValueError(msg)
        self._write_marker(self._grid_marker, json.dumps(expected) + "\n")

    @staticmethod
    def _write_marker(path: Path, content: str) -> None:
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_text(content)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    def complete_locations(self, locations: list[Location], period: Period) -> set[str]:
        """Find cells with all required fields on every day of this request."""
        paths = self.location_files(locations)
        if not paths:
            return set()
        complete = set()
        with duckdb.connect(config={"threads": 2}) as database:
            for group in batched(paths, _COMPLETE_LOCATION_BATCH, strict=False):
                rows = database.execute(
                    _COMPLETE_LOCATIONS, [group, self.dataset, period.start, period.end, period.days]
                ).fetchall()
                complete.update(key for (key,) in rows)
        return complete

    def _location_path(self, location: Location) -> Path:
        return self.directory / (sha256(location.location_id.encode()).hexdigest() + ".parquet")

    def location_files(self, locations: Sequence[Location]) -> list[str]:
        """List the published files for the requested locations."""
        return [str(path) for location in locations if (path := self._location_path(location)).is_file()]

    def published_locations(self, locations: Sequence[Location]) -> dict[str, Location]:
        """Associate each existing Parquet path with its expected identity in one pass."""
        return {str(path): location for location in locations if (path := self._location_path(location)).is_file()}

    def check_requested_coordinates(self, database: duckdb.DuckDBPyConnection, locations: Sequence[Location]) -> None:
        """Check each shortlisted ID against all of its stored observations."""
        # Native IFS centres can be written with several equivalent Float representations.
        native_ifs_grid = self._grid_marker.exists() and self.model == IFS_MODEL
        conflict = database.execute(
            _COORDINATE_CONFLICT,
            [
                [location.location_id for location in locations],
                [location.latitude for location in locations],
                [location.longitude for location in locations],
                self.dataset,
                native_ifs_grid,
            ],
        ).fetchone()
        if conflict is not None:
            msg = (
                f"Cached coordinates differ for {conflict[0]!r}. Use the original coordinates if they are consistent, "
                "or import into a new --dataset."
            )
            raise CacheProvenanceConflictError(msg)

    def files(self) -> list[str]:
        """List the published Parquet files in this dataset."""
        return [str(file) for file in sorted(self.directory.glob("*.parquet"))]

    def disk_bytes(self) -> int:
        """Measure the size of the published data."""
        return sum(Path(file).stat().st_size for file in self.files())

    def save(self, location: Location, source: str, result: ArchiveResult) -> int:
        """Merge validated rows while leaving prior files queryable on failure."""
        if not result.rows:
            return 0
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self._location_path(location)
        with path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self._write(path, location, source, result)
        return len(result.rows)

    def _write(self, path: Path, location: Location, source: str, result: ArchiveResult) -> None:
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
        try:
            with duckdb.connect() as database:
                database.execute(SCHEMA)
                if path.exists():
                    database.execute("INSERT INTO observations SELECT * FROM read_parquet(?)", [str(path)])
                    self.check_requested_coordinates(database, [location])
                rows = self._merge(database, location, source, result)
                database.execute(UPSERT, list(zip(*rows, strict=True)))
                database.execute(
                    "COPY (SELECT * FROM observations ORDER BY date) TO ? (FORMAT PARQUET)", [str(temporary)]
                )
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    def _merge(
        self, database: duckdb.DuckDBPyConnection, location: Location, source: str, result: ArchiveResult
    ) -> list[tuple[object, ...]]:
        model = self.model
        provenance = (source, model, 0, *result.coordinates)
        overlap = {}
        for day, *stored in database.execute(_OVERLAPPING_ROWS, [list(result.rows)]).fetchall():
            if tuple(stored[: len(provenance)]) != provenance:
                msg = f"Cached provenance differs on {day}. Retry with the original provenance or use a new --dataset."
                raise CacheProvenanceConflictError(msg)
            overlap[day] = stored[len(provenance) :]

        rows = []
        for day, incoming in result.rows.items():
            units = result.units.copy()
            values = incoming.copy()
            if day in overlap:
                stored_units_json, *stored_values = overlap[day]
                stored_units = json.loads(stored_units_json)
                for field, stored_value in zip(UNITS, stored_values, strict=True):
                    if values[field] is None and stored_value is not None:
                        values[field] = stored_value
                        units[field] = stored_units[field]
            rows.append(
                (
                    self.dataset,
                    location.location_id,
                    location.name,
                    day,
                    source,
                    model,
                    0,
                    location.latitude,
                    location.longitude,
                    *result.coordinates,
                    json.dumps(units, ensure_ascii=False),
                    *(values[field] for field in UNITS),
                )
            )
        return rows
