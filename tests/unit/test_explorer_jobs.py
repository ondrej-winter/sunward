import asyncio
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


@pytest.mark.parametrize("issue", ["provider", "local"])
def test_worker_keeps_private_errors_out_of_progress_and_recovery(tmp_path, monkeypatch, issue) -> None:
    cache = ParquetCache(tmp_path, "test")
    plan = preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST,)))
    private_detail = "private-error-detail"
    jobs = Jobs(cache, Lock())

    def handler(request):
        if issue == "provider":
            return httpx.Response(200, json={"error": True, "reason": private_detail})
        return httpx.Response(200, json=response(request))

    def fail_write(*_args: object) -> None:
        raise OSError(private_detail)

    mock_http(monkeypatch, httpx.MockTransport(handler))
    if issue == "local":
        monkeypatch.setattr(cache, "save", fail_write)
    jobs.start(plan)
    jobs.wait()
    status = jobs.status()
    assert status["state"] == "failed"
    assert status["message"]
    assert private_detail not in str(status)
    assert private_detail not in jobs.journal.state.read_text()
    legacy = json.loads(jobs.journal.state.read_text()) | {"message": private_detail}
    jobs.journal.state.write_text(json.dumps(legacy))
    restored = Jobs(cache, Lock()).status()
    assert restored["state"] == "paused"
    assert private_detail not in str(restored)


def test_discard_preserves_newer_job_after_another_writer_takes_over(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    plan = preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST,)))
    mock_http(monkeypatch, httpx.MockTransport(lambda _r: httpx.Response(403)))
    first = Jobs(cache, Lock())
    first.start(plan)
    first.wait()
    second = Jobs(cache, Lock())
    second.discard()
    second.start(plan)
    second.wait()
    assert first.status()["id"] != second.status()["id"]
    with pytest.raises(ValueError, match="changed"):
        first.discard()
    assert Jobs(cache, Lock()).status()["id"] == second.status()["id"]


def test_stale_start_cannot_replace_a_new_approval(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    first = Jobs(cache, Lock())
    second = Jobs(cache, Lock())
    calls = []

    def denied(request):
        calls.append(request)
        return httpx.Response(403)

    mock_http(monkeypatch, httpx.MockTransport(denied))
    first.start(preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST,))))
    first.wait()
    second.start(preview(cache, Scope(cache.dataset, (CELL.cell_id,), (SECOND,))))
    second.wait()
    assert second.status()["state"] == "failed"
    assert "changed" in str(second.status()["message"])
    assert len(calls) == 1
    assert Jobs(cache, Lock()).status()["id"] == first.status()["id"]


def test_journal_rejects_repeated_cell_days_even_when_totals_balance(tmp_path) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    plan = preview(cache, scope)
    journal = Journal(cache.directory)
    with cache.lock_import():
        journal.begin(plan, Progress("transfer", "queued", plan.missing, 0, plan.missing, queued=plan.missing))
    record = json.loads(journal.plan.read_text())
    record["batches"][1] = record["batches"][0]
    journal.plan.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="overlap"):
        Journal(cache.directory).load()


@pytest.mark.parametrize("stop", ["pause", "error", "partial"])
def test_concurrent_stop_drains_inflight_and_resumes_only_missing(tmp_path, monkeypatch, stop) -> None:
    cache = ParquetCache(tmp_path, "test")
    third = Period(date(2025, 3, 1), date(2025, 3, 2))
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND, third))
    jobs = Jobs(cache, Lock(), concurrency=2)
    calls = []
    release = asyncio.Event()

    async def handler(request):
        calls.append(request.url.params["start_date"])
        payload = response(request)
        if len(calls) == 1:
            async with asyncio.timeout(3):
                await release.wait()
            assert jobs.status()["active"] == FIRST.days + SECOND.days
        elif len(calls) == jobs.concurrency:
            release.set()
            if stop == "pause":
                jobs.pause()
            elif stop == "error":
                return httpx.Response(403)
            else:
                assert isinstance(payload["daily"], dict)
                payload["daily"]["precipitation_sum"] = [0.0, None]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs.start(preview(cache, scope))
    assert jobs.wait(5)
    assert calls == ["2025-01-01", "2025-02-01"]
    status = jobs.status()
    failed = {"pause": 0, "error": 2, "partial": 1}[stop]
    assert status["state"] == ("paused" if stop == "pause" else "failed")
    assert (status["active"], status["queued"], status["failed"]) == (0, third.days, failed)
    assert preview(cache, scope).missing == status["remaining"] == third.days + failed
    resumed = Jobs(cache, Lock(), concurrency=1)
    resumed.resume()
    assert resumed.wait(5)
    assert resumed.status()["state"] == "complete"
    retry = {"pause": [], "error": ["2025-02-01"], "partial": ["2025-02-02"]}[stop]
    assert calls[2:] == [*retry, "2025-03-01"]
    assert preview(cache, scope).missing == 0


def test_overlapping_retries_count_each_attempt_once(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    calls = []

    async def handler(request):
        start = request.url.params["start_date"]
        calls.append(start)
        if calls.count(start) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs = Jobs(cache, Lock(), concurrency=2)
    jobs.start(preview(cache, scope))
    assert jobs.wait(5)
    status = jobs.status()
    assert (status["state"], status["attempts"], status["retries"]) == ("complete", 4, 2)
    assert calls[:2] == ["2025-01-01", "2025-02-01"]


def test_writer_failure_cancels_pending_requests_before_unlock(tmp_path, monkeypatch) -> None:
    cache = ParquetCache(tmp_path, "test")
    monkeypatch.setattr("sunward.features.explorer.adapters.gaps.GRID_TILE_CELLS", 1)
    scope = Scope(cache.dataset, (CELL.cell_id, IfsCell(656, 58).cell_id), (FIRST,))
    started, cancelled = asyncio.Event(), Event()

    async def handler(request):
        async with asyncio.timeout(3):
            if not started.is_set() and float(request.url.params["longitude"]) == CELL.centre[1]:
                await started.wait()
                return httpx.Response(200, json=response(request))
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise

    def fail(*_args: object) -> None:
        raise OSError

    mock_http(monkeypatch, httpx.MockTransport(handler))
    monkeypatch.setattr(cache, "save", fail)
    jobs = Jobs(cache, Lock(), concurrency=2)
    jobs.start(preview(cache, scope))
    assert jobs.wait(5)
    assert cancelled.is_set()
    assert jobs.status()["state"] == "failed"
    with cache.lock_import():
        assert preview(cache, scope).cached == 0
