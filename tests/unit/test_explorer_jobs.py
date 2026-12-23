from datetime import date
from threading import Event, Lock

import httpx
import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import Period
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.gaps import Batch, Plan, Scope, preview
from sunward.features.explorer.adapters.jobs import Jobs, contained
from tests.unit.test_archive_cli import mock_http, synthetic_reply

CELL = IfsCell(656, 57)
FIRST = Period(date(2025, 1, 1), date(2025, 1, 2))
SECOND = Period(date(2025, 2, 1), date(2025, 2, 2))


def response(request: httpx.Request) -> dict[str, object]:
    params = request.url.params
    period = Period(date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"]))
    dates = [d.isoformat() for d in period.dates()]
    return synthetic_reply(dates) | {
        "latitude": float(params["latitude"]),
        "longitude": float(params["longitude"]),
        "hourly_units": {"temperature_2m": "°C"},
        "hourly": {
            "time": [f"{d}T{h:02}:00" for d in dates for h in range(24)],
            "temperature_2m": list(range(24)) * period.days,
        },
    }


def test_background_pause_and_resume(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    plan = preview(cache, scope)
    started, release = Event(), Event()
    calls = []

    def handler(request):
        calls.append(request.url.params["start_date"])
        started.set()
        release.wait(5)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs = Jobs(cache, Lock())
    jobs.start(plan)
    assert started.wait(5)
    assert jobs.status()["state"] == "active"
    with pytest.raises(ValueError, match=r"."):
        jobs.start(plan)
    with pytest.raises(ValueError, match="already"), cache.lock_import():
        pytest.fail("another writer entered")
    jobs.pause()
    release.set()
    jobs.wait()
    assert jobs.status()["state"] == "paused"
    assert (jobs.status()["written"], jobs.status()["remaining"]) == (2, 2)
    jobs.resume()
    jobs.wait()
    assert jobs.status()["state"] == "complete"
    assert calls == ["2025-01-01", "2025-02-01"]
    assert preview(cache, scope).missing == 0
    with pytest.raises(ValueError, match=r"."):
        jobs.resume()


@pytest.mark.parametrize(("code", "attempts"), [(503, 3), (403, 1), (200, 1)])
def test_retry_and_missing_fields(tmp_path, monkeypatch, code, attempts) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST,))
    plan = preview(cache, scope)
    calls = []

    def handler(request):
        calls.append(request)
        payload = response(request)
        if len(calls) > attempts:
            return httpx.Response(200, json=payload)
        assert isinstance(payload["daily"], dict)
        payload["daily"]["precipitation_sum"] = [0.0, None]
        return httpx.Response(code, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs = Jobs(cache, Lock())
    jobs.start(plan)
    jobs.wait()
    assert len(calls) == attempts
    assert jobs.status()["state"] == "failed"
    assert jobs.status()["remaining"] == preview(cache, scope).missing
    assert jobs.status()["failed"] == preview(cache, scope).missing

    jobs.resume()
    jobs.wait()
    assert jobs.status()["state"] == "complete"


def test_competing_writer_and_no_expansion(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST,))
    plan = preview(cache, scope)
    mock_http(monkeypatch, httpx.MockTransport(lambda _r: pytest.fail("unexpected traffic")))
    jobs = Jobs(cache, Lock())
    with cache.lock_import():
        jobs.start(plan)
        jobs.wait()
        assert jobs.status()["state"] == "failed"
        assert "already" in str(jobs.status()["message"])
    smaller = Plan(scope, 1, 1, (Batch(scope.cells, Period(FIRST.start, FIRST.start)),))
    jobs.start(smaller)
    jobs.wait()
    assert "exceed" in str(jobs.status()["message"])
    assert not contained(smaller, Plan(scope, 1, 1, (Batch(scope.cells, Period(FIRST.end, FIRST.end)),)))
    jobs.close()
