"""Opt-in acceptance against a disposable copy. No network access."""

import shutil
from datetime import date
from time import monotonic

import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import UNITS, ArchiveResult, Period
from sunward.features.explorer.adapters.checks import ENDPOINT
from sunward.features.explorer.adapters.gaps import Scope, point, preview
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
