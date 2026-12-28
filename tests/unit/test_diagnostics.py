"""Capture the same local diagnostic lines available to an operator."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from threading import Lock
from unittest.mock import Mock

import httpx
import pytest

from sunward.bootstrap.explorer import DECEMBER_DATASET, build_app
from sunward.diagnostics import current
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.explorer.adapters.gaps import Scope, preview
from sunward.features.explorer.adapters.jobs import Jobs
from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_explorer_jobs import CELL, FIRST, SECOND, response
from tests.unit.test_explorer_results import two_towns
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli

PILOT = str(Path(__file__).resolve().parents[2] / "examples/pilot.csv")
PRIVATE = "private-user-value"


@pytest.fixture(autouse=True)
def diagnostics(monkeypatch) -> None:
    monkeypatch.setenv("SUNWARD_DIAGNOSTICS", "1")


def events(stderr: str) -> list[dict]:
    lines = [line for line in stderr.splitlines() if line.startswith('{"event":"sunward.')]
    records = []
    for line in lines:
        assert PRIVATE not in line
        record = json.loads(line)
        assert datetime.fromisoformat(record["timestamp"]).tzinfo == UTC
        assert record["elapsed_ms"] >= 0
        if record["event"] in {"sunward.command", "sunward.download"}:
            assert record["archive_ms"] >= 0
        else:
            assert "attempts" not in record
        records.append(record)
    return records


def test_cli_preserves_output_and_bounds_volume(monkeypatch, tmp_path, capsys) -> None:
    path = tmp_path / f"{PRIVATE}.csv"
    path.write_text("location_id,name,latitude,longitude\n" + "".join(f"{i},{PRIVATE},47,0\n" for i in range(100)))
    args = ("compare", str(path), "--cache-dir", str(tmp_path), "--year", "2024")
    monkeypatch.delenv("SUNWARD_DIAGNOSTICS")
    assert run_cli(monkeypatch, *args) == 0
    before = capsys.readouterr()
    assert before.err == ""
    for setting in ("yes", "1"):
        monkeypatch.setenv("SUNWARD_DIAGNOSTICS", setting)
        assert run_cli(monkeypatch, *args) == 0
        after = capsys.readouterr()
        assert before.out == after.out
        if setting != "1":
            assert after.err == ""
            continue
        (record,) = events(after.err)
        assert (record["event"], record["operation"], record["outcome"]) == ("sunward.command", "compare", "success")
        assert (record["exit_code"], record["attempts"], record["level"]) == (0, 0, "INFO")
    assert current() is None


def test_cli_rejected_and_failed_keep_exit_codes(monkeypatch, capsys, tmp_path) -> None:
    for path, outcome in (
        (tmp_path / PRIVATE, "rejected"),
        (PILOT, "failed"),
    ):
        with pytest.raises(SystemExit) as exc:
            run_cli(
                monkeypatch,
                "compare",
                str(path),
                "--year",
                "2025",
                "--cache-dir",
                str(tmp_path),
                "--csv",
                str(tmp_path / PRIVATE / "output.csv"),
            )
        (record,) = events(capsys.readouterr().err)
        assert record["exit_code"] == exc.value.code == USAGE_ERROR_EXIT_CODE
        assert record["outcome"] == outcome


def test_cli_import_counts_attempts_separately(monkeypatch, capsys, tmp_path) -> None:
    path = tmp_path / f"{PRIVATE}.csv"
    path.write_text(f"location_id,name,latitude,longitude\na,{PRIVATE},47,0\nb,B,46,0\n")
    replies = iter(
        [
            httpx.ReadTimeout(PRIVATE),
            httpx.Response(503),
            httpx.Response(200, json=synthetic_reply(["2025-01-01"])),
            httpx.Response(403),
        ]
    )

    def fetch(_request):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    mock_http(monkeypatch, httpx.MockTransport(fetch))
    monkeypatch.setenv("OPEN_METEO_BASE_URL", f"https://{PRIVATE}.invalid")
    monkeypatch.setattr("sunward.features.climate.adapters.archive.sleep", lambda _: None)
    assert (
        run_cli(
            monkeypatch,
            "import",
            str(path),
            "--start",
            "2025-01-01",
            "--end",
            "2025-01-01",
            "--dataset",
            PRIVATE,
            "--cache-dir",
            str(tmp_path),
        )
        == 1
    )
    output = capsys.readouterr()
    assert [r["status"] for r in json.loads(output.out)["locations"]] == ["complete", "http_error"]
    (record,) = events(output.err)
    assert (record["operation"], record["outcome"], record["exit_code"], record["level"]) == (
        "import",
        "incomplete",
        1,
        "WARNING",
    )
    assert (record["attempts"], record["retries"], record["timeouts"], record["http_errors"]) == (4, 2, 1, 2)


def test_cli_interrupted_and_unavailable_stderr(monkeypatch, capsys) -> None:
    def cancel(_request):
        raise KeyboardInterrupt

    mock_http(monkeypatch, httpx.MockTransport(cancel))
    with pytest.raises(KeyboardInterrupt):
        run_cli(monkeypatch, "diagnose")
    (record,) = events(capsys.readouterr().err)
    assert record["outcome"] == "cancelled"
    assert record["attempts"] == 1
    assert "exit_code" not in record
    assert current() is None
    sink = Mock()
    sink.write.side_effect = BrokenPipeError
    monkeypatch.setattr("sys.stderr", sink)
    assert (
        run_cli(
            monkeypatch,
            "compare",
            PILOT,
            "--month",
            "2024-12",
        )
        == 0
    )
    sink.write.assert_called_once()


def test_http_request_isolation_and_templates(tmp_path, capsys) -> None:
    study = replace(two_towns(tmp_path), diagnostics_enabled=True)

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)),
            base_url=study.origin,
            headers={"Authorization": PRIVATE, "Origin": study.origin},
        ) as client:
            assert (await client.get("/")).is_success
            assert (await client.get("/api/downloads/status")).is_success
            assert capsys.readouterr().err == ""
            first = (await client.get("/api/results", params={"name": PRIVATE})).json()
            requests = [
                client.post("/api/results", json={"name": PRIVATE}),
                client.get(f"/api/details/{PRIVATE}/{PRIVATE}"),
                client.get("/api/map/" + PRIVATE),
                client.post("/api/downloads/pause", headers={"origin": PRIVATE}),
                client.post("/api/downloads/preview", json={"result": first["result"]}),
            ]
            replies = await asyncio.gather(*requests)
            assert [r.status_code for r in replies] == [200, 409, 422, 403, 200]
            assert replies[0].json()["result"] == first["result"]
            output = capsys.readouterr().err
            assert first["result"] not in output
            assert replies[-1].json()["token"] not in output
            records = events(output)
            assert len(records) == len(requests) + 1
            assert {r["event"] for r in records} == {"sunward.http"}
            cold, *others = records
            assert cold["snapshot"] == "rebuild"
            assert cold["weather_ms"] >= 0
            assert cold["wait_ms"] >= 0
            page = {r["operation"]: r for r in others}
            assert page["/api/results"]["snapshot"] == "hit"
            assert "weather_ms" not in page["/api/results"]
            assert page["/api/details/{key}/{town_id}"]["outcome"] == "conflict"
            assert page["/api/map/{key}"]["outcome"] == "rejected"
            assert page["unmatched"]["status"] == HTTPStatus.FORBIDDEN
            assert page["/api/downloads/preview"]["missing"] == replies[-1].json()["missing"]
            assert [r["operation"] for r in others if "snapshot" in r] == ["/api/results"]

    asyncio.run(verify())


def test_http_degraded_coverage(tmp_path, capsys) -> None:
    study = replace(two_towns(tmp_path), diagnostics_enabled=True)
    marker = ParquetCache(study.cache, DECEMBER_DATASET).directory / "grid-archive.json"

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            assert (await client.get("/api/status")).json() == {"sanremo": False}
            marker.write_text(PRIVATE)
            assert (await client.get("/api/status")).json() == {"sanremo": False}

    asyncio.run(verify())
    empty, degraded = events(capsys.readouterr().err)
    assert empty["outcome"] == "success"
    assert (degraded["outcome"], degraded["cause"], degraded["level"]) == ("degraded", "coverage_check", "WARNING")


def test_start_acknowledgement_and_worker_failure(tmp_path, monkeypatch, capsys) -> None:
    study = replace(two_towns(tmp_path), diagnostics_enabled=True)
    cache = ParquetCache(study.cache, DECEMBER_DATASET)
    mock_http(monkeypatch, httpx.MockTransport(lambda _r: pytest.fail("unexpected traffic")))
    app = build_app(study)

    async def verify() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=study.origin, headers={"Origin": study.origin}
            ) as client,
        ):
            result = (await client.get("/api/results?month=1&first=2025&last=2025")).json()["result"]
            plan = (await client.post("/api/downloads/preview", json={"result": result})).json()
            started = await client.post(f"/api/downloads/start/{plan['token']}")
            assert started.is_success
            assert (await client.get("/api/downloads/status")).is_success
        output = capsys.readouterr().err
        assert plan["token"] not in output
        assert result not in output
        _, _, *completions = events(output)
        worker, ack = sorted(completions, key=lambda r: r["event"])
        assert ack["job_id"] == worker["job_id"] == started.json()["id"]
        assert (ack["operation"], ack["outcome"]) == ("/api/downloads/start/{token}", "success")
        assert (worker["event"], worker["operation"], worker["outcome"]) == ("sunward.download", "start", "failed")
        assert (worker["cause"], worker["remaining"], worker["attempts"]) == ("lock", plan["missing"], 0)

    with cache.lock_import():
        asyncio.run(verify())


def test_retry_partial_recovery_and_completion(tmp_path, monkeypatch, capsys) -> None:
    cache = ParquetCache(tmp_path, "test")
    plan = preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST,)))
    phase = "timeout"

    def handler(request):
        if phase == "timeout":
            raise httpx.ReadTimeout(PRIVATE, request=request)
        payload = response(request)
        if phase == "partial":
            assert isinstance(payload["daily"], dict)
            payload["daily"]["precipitation_sum"] = [0.0, None]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(handler))
    monkeypatch.setattr("sunward.features.climate.adapters.archive.sleep", lambda _: None)
    jobs = Jobs(cache, Lock(), diagnostics_enabled=True)
    jobs.start(plan)
    jobs.wait()
    jobs = Jobs(cache, Lock(), diagnostics_enabled=True)
    phase = "partial"
    jobs.resume()
    jobs.wait()
    phase = "finish"
    jobs.resume()
    jobs.wait()
    failed, recovered, partial, done = records = events(capsys.readouterr().err)
    assert {r["job_id"] for r in records} == {jobs.status()["id"]}
    assert (recovered["event"], recovered["outcome"]) == ("sunward.recovery", "paused")
    runs = [r for r in records if r["event"] == "sunward.download"]
    assert [r["operation"] for r in runs] == ["start", "resume", "resume"]
    assert [r["attempts"] for r in runs] == [3, 1, 1]
    assert [r["retries"] for r in runs] == [2, 0, 0]
    assert sum(r["attempts"] for r in runs) == jobs.status()["attempts"]
    assert (failed["outcome"], failed["cause"], failed["timeouts"]) == ("failed", "timeout", 3)
    assert (partial["outcome"], partial["cause"], partial["written"], partial["remaining"]) == (
        "failed",
        "incomplete_response",
        1,
        1,
    )
    assert (done["outcome"], done["written"], done["remaining"]) == ("complete", 2, 0)
    assert "cause" not in done


def test_paused_worker_and_untrusted_journal(tmp_path, monkeypatch, capsys) -> None:
    cache = ParquetCache(tmp_path, "test")
    plan = preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND)))
    jobs = Jobs(cache, Lock(), diagnostics_enabled=True)

    def handler(request):
        jobs.pause()
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    jobs.start(plan)
    jobs.wait()
    for path in (jobs.journal.plan, jobs.journal.state):
        path.write_text(json.dumps(json.loads(path.read_text()) | {"id": PRIVATE}))
    assert Jobs(cache, Lock(), diagnostics_enabled=True).status()["state"] == "paused"
    marker = cache.directory / "grid-archive.json"
    marker.write_text(json.dumps(json.loads(marker.read_text()) | {"archive_revision": PRIVATE}))
    assert Jobs(cache, Lock(), diagnostics_enabled=True).status()["state"] == "invalid"
    jobs.journal.plan.write_text(PRIVATE)
    assert Jobs(cache, Lock(), diagnostics_enabled=True).status()["state"] == "invalid"
    paused, restored, incompatible, invalid = events(capsys.readouterr().err)
    assert (paused["outcome"], paused["written"], paused["remaining"]) == ("paused", 2, 2)
    assert restored["outcome"] == "paused"
    assert "job_id" not in restored
    assert (incompatible["cause"], invalid["cause"]) == ("coverage", "checkpoint")
    for rejected in (incompatible, invalid):
        assert (rejected["outcome"], rejected["level"]) == ("invalid", "WARNING")
        assert rejected.keys().isdisjoint({"job_id", "written", "remaining"})


def test_transport_recovery_still_reports_command_success(tmp_path, monkeypatch, capsys) -> None:
    path = tmp_path / "shortlist.csv"
    path.write_text(f"location_id,name,latitude,longitude\na,{PRIVATE},47,0\n")
    attempts = []

    def fetch(request):
        attempts.append(request)
        if len(attempts) == 1:
            raise httpx.ConnectError(PRIVATE, request=request)
        return httpx.Response(200, json=synthetic_reply(["2025-01-01"]))

    mock_http(monkeypatch, httpx.MockTransport(fetch))
    monkeypatch.setattr("sunward.features.climate.adapters.archive.sleep", lambda _: None)
    args = ("import", str(path), "--start", "2025-01-01", "--end", "2025-01-01", "--cache-dir", str(tmp_path))
    assert run_cli(monkeypatch, *args) == 0
    (record,) = events(capsys.readouterr().err)
    assert record["attempts"] == len(attempts)
    assert (record["transport_errors"], record["timeouts"], record["retries"]) == (1, 0, 1)
    assert (record["outcome"], record["level"]) == ("success", "INFO")


def test_unhandled_error_keeps_template_and_propagates(tmp_path, monkeypatch, capsys) -> None:
    study = replace(two_towns(tmp_path), diagnostics_enabled=True)
    monkeypatch.setattr(
        "sunward.features.explorer.adapters.study.DecemberStudy.read", Mock(side_effect=RuntimeError(PRIVATE))
    )

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            with pytest.raises(RuntimeError, match=PRIVATE):
                await client.get("/api/results")

    asyncio.run(verify())
    (record,) = events(capsys.readouterr().err)
    assert (record["operation"], record["outcome"], record["level"]) == ("/api/results", "failed", "ERROR")
    assert "status" not in record


def test_grid_resume_counts_and_preflight_conflicts(monkeypatch, tmp_path, capsys) -> None:
    cache = ParquetCache(tmp_path, PRIVATE)
    path = tmp_path / "cells.csv"
    path.write_text(
        f"location_id,name,latitude,longitude\n{CELL.cell_id},{PRIVATE},{CELL.centre[0]},{CELL.centre[1]}\n"
    )
    args = (
        "import-grid",
        str(path),
        "--dataset",
        PRIVATE,
        "--cache-dir",
        str(tmp_path),
        "--model",
        "ecmwf_ifs",
        "--start",
        "2025-01-01",
        "--end",
        "2025-01-02",
        "--archive-revision",
    )
    replies = iter(["interrupt", "partial", "complete"])

    def handler(request):
        mode = next(replies)
        if mode == "interrupt":
            raise KeyboardInterrupt
        payload = response(request)
        if mode == "partial":
            assert isinstance(payload["daily"], dict)
            payload["daily"]["precipitation_sum"] = [0.0, None]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(handler))
    with cache.lock_import(), pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, *args, PRIVATE)
    (busy,) = events(capsys.readouterr().err)
    assert busy["exit_code"] == exc.value.code == USAGE_ERROR_EXIT_CODE
    assert (busy["outcome"], busy["cause"], busy["level"]) == ("conflict", "lock", "WARNING")
    assert "expected_cells" not in busy
    with pytest.raises(KeyboardInterrupt):
        run_cli(monkeypatch, *args, PRIVATE)
    (cancelled,) = events(capsys.readouterr().err)
    assert (cancelled["outcome"], cancelled["expected_cells"], cancelled["complete_cells"]) == ("cancelled", 1, 0)
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *args, "changed")
    (rejected,) = events(capsys.readouterr().err)
    assert (rejected["outcome"], rejected["cause"], rejected["attempts"]) == ("rejected", "binding", 0)
    for code, cached, complete, attempts in [(1, 0, 0, 1), (0, 0, 1, 1), (0, 1, 1, 0)]:
        assert run_cli(monkeypatch, *args, PRIVATE, "--progress") == code
        output = capsys.readouterr()
        summary = json.loads(output.out)
        assert "tiles processed" in output.err
        (record,) = events(output.err)
        assert record["expected_cells"] == summary["expected_cells"] == 1
        assert record["cached_cells"] == summary["skipped_cells"] == cached
        assert record["complete_cells"] == summary["complete_cells"] == complete
        assert record["attempts"] == attempts


@pytest.mark.parametrize("stage", ["publish", "checkpoint"])
def test_worker_local_write_failure_after_retry(tmp_path, monkeypatch, capsys, stage) -> None:
    cache = ParquetCache(tmp_path, PRIVATE)
    plan = preview(cache, Scope(cache.dataset, (CELL.cell_id,), (FIRST,)))
    jobs = Jobs(cache, Lock(), diagnostics_enabled=True)
    replies = iter([503, 200])

    def handler(request):
        return httpx.Response(next(replies), json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))
    monkeypatch.setattr("sunward.features.climate.adapters.archive.sleep", lambda _: None)
    if stage == "publish":
        monkeypatch.setattr(cache, "save", Mock(side_effect=OSError(PRIVATE)))
    else:
        monkeypatch.setattr(jobs.journal, "save", Mock(side_effect=[None, OSError(PRIVATE)]))
    jobs.start(plan)
    jobs.wait()
    status = jobs.status()
    (worker,) = events(capsys.readouterr().err)
    assert (worker["outcome"], worker["cause"], worker["level"]) == ("failed", stage, "ERROR")
    assert worker["wait_ms"] >= 0
    assert (worker["attempts"], worker["retries"]) == (status["attempts"], status["retries"]) == (2, 1)
    assert worker["remaining"] == status["remaining"] == (FIRST.days if stage == "publish" else 0)


def test_http_detail_timing_and_local_data_errors(tmp_path, monkeypatch, capsys) -> None:
    study = replace(two_towns(tmp_path), diagnostics_enabled=True)
    marker = ParquetCache(study.cache, DECEMBER_DATASET).directory / "grid-archive.json"

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            key = (await client.get("/api/results")).json()["result"]
            detail = f"/api/details/{key}/3167777"
            assert (await client.get(detail)).is_success
            monkeypatch.setattr(
                "sunward.features.explorer.adapters.study.observe", Mock(side_effect=ValueError(PRIVATE))
            )
            assert (await client.get(detail)).status_code == HTTPStatus.CONFLICT
            marker.write_text(PRIVATE)
            assert (await client.get("/api/results")).status_code == HTTPStatus.CONFLICT
            (study.cache / "discovery-europe-no-fr-es-december" / "cells.csv").unlink()
            assert (await client.get("/api/results")).status_code == HTTPStatus.CONFLICT

    asyncio.run(verify())
    _, detail, weather, binding, catalogue = events(capsys.readouterr().err)
    for record in (detail, weather):
        assert record["wait_ms"] >= 0
        assert record["weather_ms"] >= 0
        assert "snapshot" not in record
    assert detail["outcome"] == "success"
    assert [r["cause"] for r in (weather, binding, catalogue)] == ["weather", "binding", "catalogue"]
    assert {r["outcome"] for r in (weather, binding, catalogue)} == {"failed"}
