import json
from datetime import date
from threading import Event, Lock

import httpx
import pytest

from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import Period
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.gaps import Batch, Plan, Scope, preview
from sunward.features.explorer.adapters.jobs import Jobs, contained
from sunward.features.explorer.adapters.journal import Journal, Progress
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


def test_restart_after_file_replacement_before_progress(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    calls = []

    def handler(request):
        if not calls:
            first.pause()
        calls.append(request.url.params["start_date"])
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    first = Jobs(cache, Lock())
    before = first.journal.save

    def stop_after_replace(progress):
        if not progress.written:
            before(progress)

    monkeypatch.setattr(first.journal, "save", stop_after_replace)
    first.start(preview(cache, scope))
    first.wait()
    jobs = Jobs(cache, Lock())
    assert jobs.status()["state"] == "paused"
    assert (jobs.status()["written"], jobs.status()["remaining"]) == (2, 2)
    assert calls == ["2025-01-01"]
    jobs.resume()
    jobs.wait()
    assert calls == ["2025-01-01", "2025-02-01"]
    assert Jobs(cache, Lock()).status() == jobs.status()


def test_recovery_refuses_new_gaps(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    jobs = Jobs(cache, Lock())

    def handler(request):
        jobs.pause()
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs.start(preview(cache, scope))
    jobs.wait()
    for path in cache.directory.glob("*.parquet"):
        path.unlink()
    after = Jobs(cache, Lock())
    assert after.status()["state"] == "invalid"
    with pytest.raises(ValueError, match=r"."):
        after.resume()


@pytest.mark.parametrize("change", ["version", "revision", "cleared"])
def test_restart_cannot_revive_obsolete_scope(tmp_path, monkeypatch, change) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    jobs = Jobs(cache, Lock())

    def handler(request):
        jobs.pause()
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs.start(preview(cache, scope))
    jobs.wait()
    if change == "revision":
        marker = cache.directory / "grid-archive.json"
        marker.write_text(marker.read_text().replace("2026-12-17", "changed"))
    elif change == "version":
        path = jobs.journal.plan
        path.write_text(path.read_text().replace('"version":1', '"version":2'))
    else:
        cache.directory.rename(tmp_path / "cleared")
    other = Jobs(cache, Lock())
    assert other.status()["state"] == ("idle" if change == "cleared" else "invalid")
    with pytest.raises(ValueError, match=r"."):
        other.resume()
    other.discard()
    assert Jobs(cache, Lock()).status()["state"] == "idle"


def test_recover_after_bounded_transient_failure(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) in {1, 2, 3}:
            return httpx.Response(503)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs = Jobs(cache, Lock())
    jobs.start(preview(cache, scope))
    jobs.wait()
    assert (jobs.status()["state"], jobs.status()["attempts"], jobs.status()["retries"]) == ("failed", 3, 2)
    restored = Jobs(cache, Lock())
    assert (restored.status()["state"], restored.status()["retries"]) == ("paused", 2)
    status = restored.status()
    assert (status["queued"], status["failed"], status["remaining"]) == (
        SECOND.days,
        FIRST.days,
        FIRST.days + SECOND.days,
    )
    restored.resume()
    restored.wait()
    assert (restored.status()["state"], restored.status()["written"], restored.status()["attempts"]) == (
        "complete",
        4,
        5,
    )
    assert preview(cache, scope).missing == 0
    restored.discard()
    assert preview(cache, scope).missing == 0


@pytest.mark.parametrize(
    "damage", ["period", "revision", "scope", "count", "attempts", "batches", "cell", "bad_row", "wrong_type"]
)
def test_damaged_journal_never_resumes_or_blocks_launch(tmp_path, damage) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST,))
    plan = preview(cache, scope)
    journal = Journal(cache.directory)
    with cache.lock_import():
        journal.begin(plan, Progress("transfer", "queued", FIRST.days, 0, FIRST.days, queued=FIRST.days))
    record = json.loads(journal.plan.read_text())
    match damage:
        case "period":
            record["scope"]["periods"] = [[]]
        case "revision":
            del record["scope"]["revision"]
        case "scope":
            record["scope"] = []
        case "count":
            record["cached"] = 1
        case "attempts":
            status = json.loads(journal.state.read_text())
            status["attempts"] = "two"
            journal.state.write_text(json.dumps(status))
        case "batches":
            record["batches"] = []
        case "cell" | "bad_row" | "wrong_type":
            key = {"cell": "wrong:656:57", "bad_row": "ecmwf_ifs:o1280:-5:0", "wrong_type": 42}[damage]
            record["scope"]["cells"] = [key]
            record["batches"][0][0] = [key]
    journal.plan.write_text(json.dumps(record))
    jobs = Jobs(cache, Lock())
    assert jobs.status()["state"] == "invalid"
    with pytest.raises(ValueError, match="resumable"):
        jobs.resume()
    jobs.discard()
    assert Jobs(cache, Lock()).status()["state"] == "idle"
