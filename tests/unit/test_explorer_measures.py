from datetime import date

import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import IFS_MODEL, UNITS, ArchiveResult, Location, Period
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.checks import ENDPOINT, REVISION
from sunward.features.explorer.adapters.weather import observe
from sunward.features.explorer.domain.measures import DEFINITIONS, Condition, Measure

CELL = IfsCell(656, 57)
POINT = Location(CELL.cell_id, "Example", *CELL.centre)
PERIOD = Period(date(2024, 12, 1), date(2024, 12, 2))


def sample(tmp_path, values) -> ParquetCache:
    cache = ParquetCache(tmp_path, "fixture")
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        rows = {day: dict(zip(UNITS, fields, strict=True)) for day, fields in zip(PERIOD.dates(), values, strict=False)}
        cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], PERIOD.days))
    return cache


def test_daily_and_period_measures(tmp_path) -> None:
    cache = sample(tmp_path, [(18000, 36000, 10, 5, 15, 0.9), (28800, 36000, 15, 8, 21, 1)])
    expected = {
        "sunshine_hours": 13,
        "sun_fraction": 65,
        "sunny_days": 1,
        "mostly_sunny_days": 2,
        "gloomy_days": 0,
        "mean_temperature_c": 12.5,
        "mean_low_c": 6.5,
        "mean_high_c": 18,
        "coldest": 5,
        "hottest": 21,
        "temperature_days": 1,
        "precipitation_mm": 1.9,
        "wet_days": 1,
        "dry_days": 1,
        "pleasant_winter_days": 1,
        "pleasant_general_days": 0,
        "combined_days": 1,
    }
    measures = tuple(Measure(k) for k in expected)
    data = observe(cache, [POINT], [PERIOD], measures)
    for m in measures:
        result = data[POINT.location_id, PERIOD, m]
        assert result.value == pytest.approx(expected[m.key]), m.key
        assert result.valid == PERIOD.days


def test_combination_and_thresholds(tmp_path) -> None:
    cache = sample(tmp_path, [(18000, 36000, 10, 5, 14, 0.9), (17500, 36000, 15, 8, 21, 0)])
    strict = Measure("combined_days", (Condition("fraction", ">", 50),))
    inclusive = Measure("combined_days", (Condition("fraction", ">=", 50),))
    pleasant = Measure("pleasant_winter_days")
    data = observe(cache, [POINT], [PERIOD], (pleasant, strict, inclusive))
    assert [data[POINT.location_id, PERIOD, m].value for m in [pleasant, strict, inclusive]] == [0, 0, 1]


def test_empty_dates_and_unrelated_coverage(tmp_path) -> None:
    cache = sample(tmp_path, [(0, 0, 10, None, None, 0)])
    measures = tuple(
        Measure(k) for k in ("sun_fraction", "pleasant_winter_days", "mean_high_c", "precipitation_mm", "gloomy_days")
    )
    data = observe(cache, [POINT], [PERIOD], measures)
    results = [data[POINT.location_id, PERIOD, m] for m in measures]
    assert [r.valid for r in results] == [0, 0, 0, 1, 1]
    assert all(r.value is None and r.missing_dates == 1 for r in results)
    assert results[0].zero_daylight == 1
    assert results[2].missing_inputs == 1


def test_bad_definition() -> None:
    assert all(d.unit and d.inputs and d.aggregation and d.version for d in DEFINITIONS.values())
    with pytest.raises(ValueError, match="measure"):
        Measure("unknown")
    with pytest.raises(ValueError, match="operator"):
        Condition("fraction", "or 1", 30)
    with pytest.raises(ValueError, match="field"):
        Condition("bogus", ">", 30)


def test_gloom_is_independent_and_resets(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "fixture")
    full = Period(date(2024, 12, 30), date(2025, 1, 2))
    december = Period(full.start, date(2024, 12, 31))
    january = Period(date(2025, 1, 1), full.end)
    run = Measure("gloomy_run")
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, REVISION, model=IFS_MODEL)
        for missing in (True, False):
            rows: dict[date, dict[str, float | None]] = {
                day: dict(zip(UNITS, [sun, 0, 10, 5, 15, 0], strict=True))
                for day, sun in zip(full.dates(), [3600, 0, None if missing else 0, 3600], strict=True)
            }
            cache.save(POINT, ENDPOINT, ArchiveResult(CELL.centre, [], dict(UNITS), rows, [], [], full.days))
            data = observe(cache, [POINT], [full, december, january], (run,))
            assert [data[POINT.location_id, p, run].value for p in (full, december, january)] == (
                [None, 1, None] if missing else [2, 1, 1]
            )
