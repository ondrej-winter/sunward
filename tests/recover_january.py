"""Opt-in acceptance against a disposable copy. No network access."""

import shutil
from collections import Counter
from datetime import date
from itertools import batched
from pathlib import Path
from threading import Lock
from time import monotonic

import duckdb
import httpx
import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import IFS_MODEL, UNITS, ArchiveResult, Period
from sunward.features.explorer.adapters.checks import ENDPOINT
from sunward.features.explorer.adapters.gaps import Scope, point, preview
from sunward.features.explorer.adapters.jobs import Jobs
from tests.replay_december import CELL_COUNT, CELL_DAYS, DATASET, REFERENCE, STUDY

JANUARY = tuple(Period(date(y, 1, 1), date(y, 1, 31)) for y in range(2017, 2026))
DECEMBER = tuple(Period(date(y, 12, 1), date(y, 12, 31)) for y in range(2017, 2026))
EXPECTED = 8_481_848


@pytest.fixture
def copy_cache(tmp_path) -> ParquetCache:
    original = ParquetCache(STUDY.parent, DATASET)
    target = ParquetCache(tmp_path, DATASET)
    target.directory.mkdir()
    shutil.copy2(original.directory / "grid-archive.json", target.directory)
    for path in original.files():
        shutil.copy2(path, target.directory)
    return target


def test_preview_only(copy_cache) -> None:
    cache = copy_cache
    cells = tuple(row.location_id for row in read_shortlist(STUDY / "cells.csv"))
    assert len(cells) == CELL_COUNT
    location = point(REFERENCE)
    rows: dict[date, dict[str, float | None]] = {day: dict.fromkeys(UNITS, 0.0) for day in JANUARY[-1].dates()}
    with cache.lock_import():
        cache.save(
            location,
            ENDPOINT,
            ArchiveResult((location.latitude, location.longitude), [], dict(UNITS), rows, [], [], len(rows)),
        )
    scope = Scope(cache.dataset, cells, JANUARY + DECEMBER)
    timestamp = cache.directory.stat().st_mtime_ns
    start = monotonic()
    plan = preview(cache, scope)
    print(f"preview {monotonic() - start:.3f}s: {plan.summary()}")  # noqa: T201 - replay evidence
    assert (plan.missing, plan.cached, len(plan.batches)) == (EXPECTED, CELL_DAYS + 31, 13688)
    assert cache.directory.stat().st_mtime_ns == timestamp


class Controlled:
    """Supply deterministic decoded observations at the archive adapter boundary."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.pause: Jobs | None = None
        self.fail = False
        self.failed = 0
        self.log: list[tuple[tuple[str, ...], Period]] = []
        self.rows: dict[Period, dict[date, dict[str, float | None]]] = {
            p: {d: dict.fromkeys(UNITS, float(d.year + d.day)) for d in p.dates()} for p in JANUARY
        }

    def fetch(self, _client, _url, locations, period, *, model) -> dict[tuple[float, float], ArchiveResult]:
        assert model == IFS_MODEL
        if self.fail:
            self.failed += 1
            msg = "Controlled outage"
            raise ArchiveError(msg, status="http_error", http_status=503, retryable=True)
        if self.pause:
            self.pause.pause()
            self.pause = None
        self.log.append((tuple(p.location_id for p in locations), period))
        if len(self.log) % 1000 == 0:
            print(f"{len(self.log)} controlled batches", flush=True)  # noqa: T201 - replay evidence
        rows = self.rows[period]
        return {
            (p.latitude, p.longitude): ArchiveResult(
                (p.latitude, p.longitude), [], dict(UNITS), rows, [], [], len(rows)
            )
            for p in locations
        }


def _verify_files(original: ParquetCache, cache: ParquetCache, clean: ParquetCache) -> None:
    with duckdb.connect(config={"threads": 2}) as db:
        total = 0
        for paths in batched(original.files(), 256, strict=False):
            names = [Path(p).name for p in paths]
            db.read_parquet(list(paths)).create_view("original", replace=True)
            db.read_parquet([str(cache.directory / p) for p in names]).create_view("restored", replace=True)
            db.read_parquet([str(clean.directory / p) for p in names]).create_view("clean", replace=True)
            assert not db.sql(
                "SELECT * FROM original EXCEPT ALL SELECT * FROM restored WHERE month(date)=12"
            ).fetchall()
            assert not db.sql("SELECT * FROM restored EXCEPT ALL SELECT * FROM clean").fetchall()
            assert not db.sql("SELECT * FROM clean EXCEPT ALL SELECT * FROM restored").fetchall()
            count, unique = db.sql("SELECT count(*),count(DISTINCT (location_id,date)) FROM restored").fetchall()[0]
            assert count == unique
            total += count
        assert total == CELL_DAYS * 2


def test_bulk_recovery(copy_cache, monkeypatch, tmp_path) -> None:
    cache = copy_cache
    clean = ParquetCache(tmp_path / "clean", DATASET)
    original = ParquetCache(STUDY.parent, DATASET)
    before = original.directory.stat().st_mtime_ns

    def offline(*_args: object, **_kwargs: object):
        pytest.fail("No network allowed")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    archive = Controlled()
    monkeypatch.setattr("sunward.features.climate.adapters.archive.fetch_grid_tile", archive.fetch)
    jobs = Jobs(cache, archive.lock)
    single = Scope(cache.dataset, (REFERENCE,), (JANUARY[-1],), town="3166848", reference="3167777", target=REFERENCE)
    first = preview(cache, single)
    assert first.automatic()
    jobs.start(first)
    jobs.wait()
    assert preview(cache, single).missing == 0
    assert len(archive.log) == 1
    shutil.copytree(cache.directory, clean.directory, ignore=shutil.ignore_patterns(".explorer-job"))
    scope = Scope(
        cache.dataset, tuple(row.location_id for row in read_shortlist(STUDY / "cells.csv")), JANUARY + DECEMBER
    )
    plan = preview(cache, scope)
    assert plan.missing == EXPECTED
    assert len(archive.log) == 1
    archive.pause = jobs
    jobs.start(plan)
    jobs.wait()
    assert jobs.status()["state"] == "paused"
    assert preview(cache, single).missing == 0
    jobs = Jobs(cache, archive.lock)
    assert jobs.status()["state"] == "paused"
    archive.fail = True
    jobs.resume()
    jobs.wait()
    assert (jobs.status()["state"], archive.failed) == ("failed", 3)
    archive.fail = False
    jobs.resume()
    jobs.wait()
    assert jobs.status()["state"] == "complete"
    recovered = archive.log[1:]
    archive.log = []
    fresh = Jobs(clean, archive.lock)
    fresh.start(plan)
    fresh.wait()
    assert fresh.status()["state"] == "complete"
    assert Counter(recovered) == Counter(archive.log)
    _verify_files(original, cache, clean)
    assert original.directory.stat().st_mtime_ns == before
