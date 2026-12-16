"""Persist complete per-location Parquet files with atomic replacement."""

from __future__ import annotations

import fcntl
import json
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

import duckdb

from sunward.features.climate.domain import MODEL, UNITS

if TYPE_CHECKING:
    from sunward.features.climate.domain import ArchiveResult, Location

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
UPSERT = "INSERT OR REPLACE INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"


class ParquetCache:
    """Store a dataset as one independently replaceable file per location."""

    def __init__(self, root: Path, dataset: str) -> None:
        if not dataset.strip():
            msg = "The dataset ID must be nonempty."
            raise ValueError(msg)
        self.dataset = dataset
        self.directory = root / sha256(dataset.encode()).hexdigest()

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
        path = self.directory / (sha256(location.location_id.encode()).hexdigest() + ".parquet")
        with path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self._write(path, location, source, result)
        return len(result.rows)

    def _write(self, path: Path, location: Location, source: str, result: ArchiveResult) -> None:
        metadata = (
            source,
            MODEL,
            0,
            location.latitude,
            location.longitude,
            *result.coordinates,
            json.dumps(result.units, ensure_ascii=False),
        )
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
        try:
            with duckdb.connect() as database:
                database.execute(SCHEMA)
                if path.exists():
                    database.execute("INSERT INTO observations SELECT * FROM read_parquet(?)", [str(path)])
                database.executemany(
                    UPSERT,
                    [
                        (
                            self.dataset,
                            location.location_id,
                            location.name,
                            day,
                            *metadata,
                            *(values[field] for field in UNITS),
                        )
                        for day, values in result.rows.items()
                    ],
                )
                database.execute(
                    "COPY (SELECT * FROM observations ORDER BY date) TO ? (FORMAT PARQUET)", [str(temporary)]
                )
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
