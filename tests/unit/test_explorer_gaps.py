from dataclasses import replace
from datetime import date
from unittest.mock import Mock, patch

import duckdb
import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import IFS_MODEL, UNITS, ArchiveResult, Location, Period
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.checks import ENDPOINT, REVISION
from sunward.features.explorer.adapters.downloads import Downloads
from sunward.features.explorer.adapters.gaps import Plan, Scope, load_checked, preview
from sunward.features.explorer.adapters.study import DecemberStudy

MONTH = Period(date(2025, 1, 1), date(2025, 1, 31))
CELL = IfsCell(656, 57)
POINT = Location(CELL.cell_id, "Sanremo", *CELL.centre)


def test_partial_union_and_estimate(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id, CELL.cell_id), (MONTH, Period(date(2025, 1, 2), date(2025, 1, 31))))
    plan = preview(cache, scope)
    assert (plan.cached, plan.missing, len(plan.batches)) == (0, 31, 1)
    assert not cache.directory.exists()
    rows: dict[date, dict[str, float | None]] = {d: dict.fromkeys(UNITS, 0.0) for d in MONTH.dates()}
    del rows[date(2025, 1, 4)]
    rows[date(2025, 1, 5)]["precipitation_sum"] = None
    del rows[date(2025, 1, 31)]
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], MONTH.days))
    plan = preview(cache, scope)
    assert (plan.cached, plan.missing) == (28, 3)
    assert [(b.period.start.day, b.period.end.day) for b in plan.batches] == [(4, 5), (31, 31)]
    assert plan.summary()["requests"] == len(plan.batches)


def test_cell_limit_and_incompatible_source(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    cells = tuple(IfsCell(656, i).cell_id for i in range(41))
    scope = Scope(cache.dataset, cells, (MONTH,))
    plan = preview(cache, scope)
    assert [len(b.cells) for b in plan.batches] == [20, 20, 1]
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, "different", model=IFS_MODEL)
    with pytest.raises(ValueError, match="revision"):
        preview(cache, scope)


@pytest.mark.parametrize("bad", ["endpoint", "units", "cell", "point", "nonfinite", "unit_shape"])
def test_reject_incompatible_rows(tmp_path, bad) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (MONTH,))
    rows: dict[date, dict[str, float | None]] = {MONTH.start: dict.fromkeys(UNITS, 0.0)}
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        p = Location(POINT.location_id, "Wrong point", 0, 0) if bad == "point" else POINT
        coords = (0.0, 0.0) if bad == "cell" else CELL.centre
        units: dict[str, object] = dict(UNITS)
        if bad == "units":
            units["precipitation_sum"] = "inches"
        if bad == "nonfinite":
            rows[MONTH.start]["precipitation_sum"] = float("nan")
        cache.save(
            p, "invalid" if bad == "endpoint" else ENDPOINT, ArchiveResult(coords, [], units, rows, [], [], MONTH.days)
        )
        if bad == "unit_shape":
            path = cache.files()[0]
            with duckdb.connect() as db:
                db.execute("CREATE TABLE corrupt AS SELECT * REPLACE('[]' AS units) FROM read_parquet(?)", [path])
                db.execute("COPY corrupt TO ? (FORMAT PARQUET)", [path])
    with pytest.raises(ValueError, match=r"."):
        preview(cache, scope)


def test_scope_changes_and_single_use(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (MONTH,))
    study = DecemberStudy(cache, tmp_path, None, "fixture")
    searches = Mock()
    downloads = Downloads(study, searches)
    with pytest.raises(ValueError, match="expired"):
        downloads.consume("missing")
    with patch.object(study, "scope", return_value=scope):
        searches.snapshot.return_value = (None, Mock(groups=()), None)
        first = downloads.prepare("result", "")
        assert downloads.consume(str(first["token"])).scope == scope
        with pytest.raises(ValueError, match="expired"):
            downloads.consume(str(first["token"]))
        next_plan = downloads.prepare("result", "")
        rows: dict[date, dict[str, float | None]] = {MONTH.start: dict.fromkeys(UNITS, 0.0)}
        with cache.lock_import():
            cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
            cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], MONTH.days))
        with pytest.raises(ValueError, match="Coverage changed"):
            downloads.consume(str(next_plan["token"]))
    with pytest.raises(ValueError, match="dataset"):
        preview(cache, Scope("other", (), ()))


def test_unknown_cost_or_broader_actions_need_confirmation(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (MONTH,), town="3166848", target=CELL.cell_id)
    assert preview(cache, scope).automatic()
    for change in (
        {"town": ""},
        {"cells": (CELL.cell_id, IfsCell(656, 58).cell_id)},
        {"periods": (MONTH, Period(date(2024, 1, 1), date(2024, 1, 31)))},
        {"periods": (Period(date(2024, 12, 31), date(2025, 1, 1)),)},
    ):
        assert not preview(cache, replace(scope, **change)).automatic()
    monkeypatch.setattr(Plan, "summary", lambda _s: {"bytes": None, "seconds": None})
    assert not preview(cache, scope).automatic()


def test_multi_year_stay_keeps_grid_requests_bounded_across_resume(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    full = Period(date(2023, 12, 31), date(2025, 1, 1))
    scope = Scope(cache.dataset, (CELL.cell_id,), (full,), town="3166848", target=CELL.cell_id)
    plan = preview(cache, scope)
    assert [batch.period.days for batch in plan.batches] == [366, 2]
    assert plan.missing == full.days
    assert not plan.automatic()
    assert plan.summary()["bytes"] is None
    assert plan.summary()["seconds"] is None
    assert tuple(day for batch in plan.batches for day in batch.period.dates()) == tuple(full.dates())
    rows: dict[date, dict[str, float | None]] = {full.start: dict.fromkeys(UNITS, 0.0)}
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], 1))
    remaining = preview(cache, scope).batches
    assert [batch.period.days for batch in remaining] == [365, 2]
    assert remaining[1] == plan.batches[1]


def test_mixed_unit_metadata_checks_all_duplicate_dates_in_one_batch(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    cells = [IfsCell(656, i) for i in range(4)]
    points = [Location(c.cell_id, "Place", *c.centre) for c in cells]
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        for location, cell in zip(points, cells, strict=True):
            for day, units in [(MONTH.start, {"time": "iso8601", **UNITS}), (MONTH.end, dict(UNITS))]:
                rows: dict[date, dict[str, float | None]] = {day: dict.fromkeys(UNITS, 0.0)}
                cache.save(location, ENDPOINT, ArchiveResult(cell.centre, [], dict(units), rows, [], [], 1))

    files = cache.published_locations(points)
    paths = list(files)
    with duckdb.connect() as db:
        calls = Mock(wraps=db)
        load_checked(calls, cache.dataset, files)
        # Check coordinates with metadata, then check duplicate dates across groups.
        max_queries = 2
        assert calls.execute.call_count <= max_queries
        db.execute("CREATE TABLE corrupt AS SELECT * REPLACE(? AS date) FROM read_parquet(?)", [MONTH.start, paths[-1]])
        db.execute("COPY corrupt TO ? (FORMAT PARQUET)", [paths[-1]])
        with pytest.raises(ValueError, match="Repeated dates"):
            load_checked(db, cache.dataset, files)


def test_scan_rejects_moved_coordinates_outside_the_requested_period(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (MONTH,))
    older = date(2024, 12, 31)
    rows: dict[date, dict[str, float | None]] = {d: dict.fromkeys(UNITS, 0.0) for d in [older, *MONTH.dates()]}
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], len(rows)))
        path = cache.files()[0]
        with duckdb.connect() as db:
            db.execute(
                "CREATE TABLE moved AS SELECT * REPLACE (CASE WHEN date=? THEN 0 ELSE requested_latitude END "
                "AS requested_latitude) FROM read_parquet(?)",
                [older, path],
            )
            db.execute("COPY moved TO ? (FORMAT PARQUET)", [path])
    with pytest.raises(ValueError, match="identity"):
        preview(cache, scope)
