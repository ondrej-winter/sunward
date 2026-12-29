import asyncio
import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Lock
from typing import Unpack
from unittest.mock import Mock
from zipfile import ZipFile

import httpx
import pytest

from sunward.bootstrap.explorer import ExplorerOptions, build_app
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import IFS_MODEL
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.europe import DATASET
from sunward.features.explorer.adapters.gaps import preview
from sunward.features.explorer.adapters.jobs import Jobs
from sunward.features.explorer.domain.downloads import ENDPOINT, Scope
from tests.unit.test_archive_cli import mock_http
from tests.unit.test_explorer_jobs import CELL, FIRST, SECOND, response
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli, unexpected_request
lazy from sunward.features.runtime_configuration.application.dtos import AppSettings

EUROPE = "catalogue-europe"
MONTH = ("--month", "2025-12")
LOCAL = ("catalogue", "build", "--geonames", ".", "--catalogue-date", "2025-01-01")


@pytest.fixture
def local(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "countryInfo.txt").write_text("".join(c + "\t" * 8 + "EU\n" for c in ("FR", "ES", "IT", "RU")))
    with ZipFile(tmp_path / "cities500.zip", "w") as archive:
        archive.writestr(
            "cities500.txt",
            "1\tSanremo\t\t\t43.81725\t7.7772\tP\tPPL\tIT\t\t08\t\t\t\t1234\n"
            "2\tShared\t\t\t43.81725\t7.7772\tP\tPPL\tFR\n"
            "3\tIsland\t\t\t28\t-16\tP\tPPL\tES\n"
            "4\tRemote\t\t\t70\t80\tP\tPPL\tRU\n"
            "5\tOther\t\t\t40\t-1\tP\tPPL\tUS\n",
        )
    return tmp_path / ".sunward-cache"


def test_reusable_all_europe_snapshot(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    for command in (LOCAL, LOCAL, ("catalogue", "stats")):
        assert run_cli(monkeypatch, *command) == 0
        data = json.loads(capsys.readouterr().out)
        assert data["towns_by_country"] == {"ES": 1, "FR": 1, "IT": 1}
        assert data["unmatched_towns"] == {"outside_archive": 1}
        assert (data["matched_towns"], data["candidate_cells"]) == (3, 2)
        assert data["date"] == "2025-01-01"
    catalogue = local / EUROPE
    assert [t.name for t in read_shortlist(catalogue / "towns.csv")] == ["Sanremo", "Shared", "Island"]
    assert len(read_shortlist(catalogue / "cells.csv")) == len({"Sanremo", "Island"})
    with (catalogue / "evidence.csv").open() as stream:
        first = next(csv.DictReader(stream))
        assert (first["population"], first["admin1_code"]) == ("1234", "08")
    assert run_cli(monkeypatch, "prefetch", "--start", "2024-01-01", "--end", "2025-12-31") == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["towns"], data["cells"], data["missing"], data["requests"]) == (3, 2, 1462, 2)
    assert (data["state"], data["concurrency"]) == ("preview", 8)
    assert not ParquetCache(local, DATASET).directory.exists()
    assert run_cli(monkeypatch, "prefetch", "--country", "fr", "--country", "IT", *MONTH, "--dry-run") == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["towns"], data["cells"], data["missing"], data["requests"]) == (2, 1, 31, 1)


def _all_countries(directory: Path) -> None:
    records = [
        ("1", "Sanremo", "43.81725", "7.7772", "P", "PPLA3", "IT", "47043"),
        ("2", "Hamlet", "43.81725", "7.7772", "P", "PPL", "FR", "17"),
        ("3", "Neighbourhood", "43.81725", "7.7772", "P", "PPLX", "IT", "0"),
        ("4", "Remote", "70", "80", "P", "PPL", "RU", "0"),
        ("5", "Other country", "40", "-1", "P", "PPL", "US", "2000"),
        ("6", "Island", "28", "-16", "P", "PPL", "ES", "0"),
        ("7", "Region", "44.4", "8.9", "A", "ADM1", "IT", "1000"),
        ("8", "Hill", "44", "9", "T", "HLL", "IT", "0"),
    ]
    with ZipFile(directory / "allCountries.zip", "w") as archive:
        archive.writestr(
            "allCountries.txt",
            "".join(
                f"{key}\t{name}\t\t\t{lat}\t{lon}\t{kind}\t{code}\t{country}\t\t08\tIM\t008055\t04\t"
                f"{population}\t15\t22\tEurope/Rome\t2025-01-01\n"
                for key, name, lat, lon, kind, code, country, population in records
            ),
        )


def test_build_from_geonames_once(local, monkeypatch, capsys) -> None:
    _all_countries(local.parent)
    requests = []

    def serve(request):
        assert request.url.host == "download.geonames.org"
        name = request.url.path.split("/")[-1]
        requests.append(name)
        return httpx.Response(200, content=(local.parent / name).read_bytes())

    mock_http(monkeypatch, httpx.MockTransport(serve))
    for _ in range(2):
        assert run_cli(monkeypatch, "catalogue", "build", "--cache-dir", "custom") == 0
        assert json.loads(capsys.readouterr().out)["directory"] == f"custom/{EUROPE}"
    assert requests == ["allCountries.zip", "countryInfo.txt"]
    assert not local.exists()


def test_failed_build_leaves_no_catalogue(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(503)))
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "catalogue", "build")
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "Cannot download GeoNames" in capsys.readouterr().err
    assert not list(local.iterdir())
    assert run_cli(monkeypatch, *LOCAL) == 0
    before = (local / EUROPE / "scope.json").read_bytes()
    (local.parent / "countryInfo.txt").write_text("different")
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *LOCAL)
    assert (local / EUROPE / "scope.json").read_bytes() == before


@pytest.mark.parametrize("records", ["", "1\tTown\t\t\t42\t9\tP\tPPL\tIT\n" * 2])
def test_bad_inputs_never_publish(local, records, monkeypatch) -> None:
    with ZipFile(local.parent / "cities500.zip", "w") as archive:
        archive.writestr("cities500.txt", records)
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *LOCAL)
    assert not list(local.iterdir())


def test_reject_invalid_scope_before_weather(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "prefetch", *MONTH)
    assert "catalogue build" in capsys.readouterr().err
    assert run_cli(monkeypatch, *LOCAL) == 0
    for flags in [
        (*MONTH, "--concurrency", "0"),
        (*MONTH, "--concurrency", "33"),
        (*MONTH, "--concurrency", "1.5"),
        (*MONTH, "--concurrency", "adaptive"),
        ("--year", "2016"),
        ("--year", "9999"),
        (*MONTH, "--country", "xx"),
        (*MONTH, "--country", "RU"),
    ]:
        with pytest.raises(SystemExit):
            run_cli(monkeypatch, "prefetch", *flags, "--start-download")
    cache = ParquetCache(local, DATASET)
    with cache.lock_import():
        cache.bind_grid(ENDPOINT, "other-revision", model=IFS_MODEL)
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "prefetch", *MONTH, "--start-download")
    assert "revision" in capsys.readouterr().err
    (local / EUROPE / "evidence.csv").write_text("truncated")
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "prefetch", *MONTH, "--start-download")
    assert "modified exports" in capsys.readouterr().err


def test_prefetch_route_is_checked_only_for_downloads(local, monkeypatch, capsys) -> None:
    monkeypatch.setenv("SUNWARD_PREFETCH_ROUTE", "https://other.example")
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    assert run_cli(monkeypatch, *LOCAL) == 0
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--dry-run") == 0
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "prefetch", *MONTH, "--start-download")
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "SUNWARD_PREFETCH_ROUTE" in capsys.readouterr().err
    assert not ParquetCache(local, DATASET).directory.exists()


def test_cancel_active_download_drains_inflight_and_forgets_approval(tmp_path, monkeypatch, capsys) -> None:
    cache = ParquetCache(tmp_path, "custom")
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST, SECOND))
    started, release = Event(), Event()
    calls = []

    def serve(request):
        calls.append(request.url.params["start_date"])
        started.set()
        release.wait(5)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(serve))
    jobs = Jobs(cache, Lock())
    jobs.start(preview(cache, scope))
    try:
        assert started.wait(5)
        command = ("prefetch", "--cancel", "--cache-dir", str(tmp_path), "--dataset", "custom")
        for _ in range(2):
            assert run_cli(monkeypatch, *command) == 0
            assert json.loads(capsys.readouterr().out) == {"dataset": "custom", "state": "cancelling"}
    finally:
        release.set()
        jobs.wait()
    assert calls == ["2025-01-01"]
    assert jobs.status()["state"] == "cancelled"
    assert preview(cache, scope).cached == FIRST.days
    assert Jobs(cache, Lock()).status()["state"] == "idle"
    jobs.start(preview(cache, scope))
    jobs.wait()
    assert jobs.status()["state"] == "complete"
    assert calls == ["2025-01-01", "2025-02-01"]


def test_cancel_during_coverage_recheck_never_starts_transfer(local, monkeypatch, capsys) -> None:
    cache = ParquetCache(local, DATASET)
    scope = Scope(cache.dataset, (CELL.cell_id,), (FIRST,))
    started, release = Event(), Event()

    def recheck(cache, scope):
        started.set()
        release.wait(5)
        return preview(cache, scope)

    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.setattr("sunward.features.explorer.adapters.jobs.preview", recheck)
    jobs = Jobs(cache, Lock())
    jobs.start(preview(cache, scope))
    try:
        assert started.wait(5)
        assert run_cli(monkeypatch, "prefetch", "--cancel") == 0
        assert json.loads(capsys.readouterr().out)["state"] == "cancelling"
    finally:
        release.set()
        jobs.wait()
    assert jobs.status()["state"] == "cancelled"
    assert jobs.status()["attempts"] == 0
    assert not cache.files()


def test_cancel_stopped_download_without_catalogue_keeps_weather(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    tile = timedelta(days=3)
    monkeypatch.setattr("sunward.features.explorer.adapters.gaps._TILE_LENGTH", tile)

    def serve(request):
        if request.url.params["start_date"] == "2025-12-01":
            return httpx.Response(200, json=response(request))
        return httpx.Response(403)

    mock_http(monkeypatch, httpx.MockTransport(serve))
    command = ("prefetch", *MONTH, "--country", "IT", "--concurrency", "1")
    assert run_cli(monkeypatch, *command, "--start-download") == 1
    capsys.readouterr()
    cache = ParquetCache(local, DATASET)
    explorer = Jobs(cache, Lock())
    assert explorer.status()["state"] == "paused"
    (local / EUROPE).rename(local / "offline")
    for state in ("cancelled", "idle"):
        assert run_cli(monkeypatch, "prefetch", "--cancel") == 0
        assert json.loads(capsys.readouterr().out) == {"dataset": DATASET, "state": state}
    assert Jobs(cache, Lock()).status()["state"] == "idle"
    assert explorer.status()["state"] == "idle"
    (local / "offline").rename(local / EUROPE)
    assert run_cli(monkeypatch, *command) == 0
    assert json.loads(capsys.readouterr().out)["cached"] == tile.days


def test_cancel_empty_dataset_is_a_no_op(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, "prefetch", "--cancel") == 0
    assert json.loads(capsys.readouterr().out) == {"dataset": DATASET, "state": "idle"}
    assert not local.exists()


@pytest.mark.parametrize(
    "flags",
    [
        MONTH,
        ("--year", "2025"),
        ("--start", "2025-01-01"),
        ("--end", "2025-01-01"),
        ("--country", "IT"),
        ("--concurrency", "8"),
        ("--concurrency", "auto"),
        ("--dry-run",),
        ("--start-download",),
    ],
)
def test_cancel_rejects_selection_and_transfer_flags(local, monkeypatch, flags) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "prefetch", "--cancel", *flags)
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert not local.exists()


def test_cancel_does_not_interfere_with_unrelated_writer(local, monkeypatch, capsys) -> None:
    cache = ParquetCache(local, DATASET)
    with cache.lock_import(), pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "prefetch", "--cancel")
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "already writing" in capsys.readouterr().err


@pytest.mark.parametrize("resume_args", [(), ("--concurrency", "auto")])
def test_partial_download_resumes_only_missing_days(local, monkeypatch, capsys, resume_args) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    calls = []

    def serve(request):
        url = request.url
        calls.append((str(url.copy_with(query=None)), url.params["start_date"], url.params["end_date"]))
        payload = response(request)
        if len(calls) == 1:
            assert isinstance(payload["daily"], dict)
            payload["daily"]["precipitation_sum"] = [0.0, None]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(serve))
    command = ("prefetch", "--start", "2025-01-01", "--end", "2025-01-02", "--country", "IT", "--start-download")
    assert run_cli(monkeypatch, *command) == 1
    assert json.loads(capsys.readouterr().out)["remaining"] == 1
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "prefetch", *MONTH, "--country", "ES", "--start-download")
    assert "paused" in capsys.readouterr().err
    # A hosted upgrade must reuse the old public-route checkpoint and saved day.
    monkeypatch.setenv("SUNWARD_PREFETCH_ROUTE", "internal")
    assert run_cli(monkeypatch, *command, *resume_args) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert (resumed["state"], resumed["source"]) == ("complete", ENDPOINT)
    monkeypatch.delenv("SUNWARD_PREFETCH_ROUTE")
    assert run_cli(monkeypatch, *command) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["cached"], data["missing"], data["requests"]) == (2, 0, 0)
    assert calls == [
        (ENDPOINT, "2025-01-01", "2025-01-02"),
        ("http://ifs-archive:8080/v1/archive", "2025-01-02", "2025-01-02"),
    ]
    assert ParquetCache(local, DATASET).files()


@pytest.mark.parametrize("source", ["legacy", "raw", "built", "custom"])
def test_explorer_opens_catalogue(local, monkeypatch, source) -> None:
    if source != "legacy":
        _all_countries(local.parent)
    assert run_cli(monkeypatch, *LOCAL) == 0
    (local / "index.html").write_text("Sunward")

    def launch(settings: AppSettings, *, browser: bool, **options: Unpack[ExplorerOptions]) -> int:
        assert not browser

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=build_app(settings, **options)),
                base_url=settings.origin,
            ) as client:
                data = (await client.get("/api/results?reference=")).json()
                assert data["catalogue"]["dataset"] == ("custom-weather" if source == "custom" else "ifs-europe")
                assert data["excluded"] == []
                assert (data["total"], data["cells"]) == (3 if source == "legacy" else 4, 2)
                assert data["catalogue"]["archive"] == ("cities500.zip" if source == "legacy" else "allCountries.zip")
                assert data["catalogue"]["restricted"] is False
                assert data["catalogue"]["cutoff"] == pytest.approx(9.0)
                assert data["catalogue"]["date"] == "2025-01-01"

        asyncio.run(verify())
        return 0

    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    inputs = {
        "raw": ("--geonames", ".", "--catalogue-date", "2025-01-01"),
        "custom": ("--dataset", "custom-weather"),
    }.get(source, ())
    assert run_cli(monkeypatch, "explore", "--assets", str(local), "--no-browser", *inputs) == 0


def test_december_replay_keeps_historical_exclusions(local, monkeypatch) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    _all_countries(local.parent)
    (local / "index.html").write_text("Sunward")

    def launch(settings: AppSettings, *, browser: bool, **options: Unpack[ExplorerOptions]) -> int:
        assert not browser

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=build_app(settings, **options)),
                base_url=settings.origin,
            ) as client:
                data = (await client.get("/api/results?reference=")).json()
                assert data["catalogue"]["dataset"] == "ifs-europe-no-fr-es-december"
                assert data["excluded"] == ["ES", "FR"]
                assert data["catalogue"]["archive"] == "cities500.zip"
                assert data["catalogue"]["cutoff"] == pytest.approx(25.0)
                assert [row["country"] for row in data["rows"]] == ["IT"]

        asyncio.run(verify())
        return 0

    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    assert (
        run_cli(
            monkeypatch,
            "explore",
            "--assets",
            str(local),
            "--no-browser",
            "--december-study",
            "--geonames",
            ".",
        )
        == 0
    )


def test_download_requires_explicit_flag(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    assert run_cli(monkeypatch, *LOCAL) == 0
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "prefetch", *MONTH, "--start-d")
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "unrecognized arguments" in capsys.readouterr().err
    assert not ParquetCache(local, DATASET).directory.exists()


def test_ifs_cutoff_includes_boundary_and_rejects_longer_matches(local, monkeypatch, capsys) -> None:
    island_latitude = 28
    monkeypatch.setattr(IfsCell, "distance_km", lambda _cell, lat, _lon: 9.001 if lat == island_latitude else 9.0)
    assert run_cli(monkeypatch, *LOCAL) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["max_distance_km"] == pytest.approx(9.0)
    assert data["towns_by_country"] == {"FR": 1, "IT": 1}
    assert data["unmatched_towns"]["over_distance_cutoff"] == 1
    assert run_cli(monkeypatch, "prefetch", *MONTH) == 0
    assert json.loads(capsys.readouterr().out)["cells"] == 1
    assert not ParquetCache(local, DATASET).directory.exists()


@pytest.mark.parametrize("changed", [False, True])
def test_existing_catalogue_upgrade_is_offline_and_checks_exports(local, monkeypatch, capsys, changed) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    path = local / EUROPE / "scope.json"
    old = json.loads(path.read_text())
    old["max_distance_km"] = 25.0
    path.write_text(json.dumps(old))
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "prefetch", *MONTH)
    assert "catalogue build" in capsys.readouterr().err
    if changed:
        monkeypatch.setattr(IfsCell, "distance_km", lambda _cell, _lat, _lon: 1.0)
        with pytest.raises(SystemExit):
            run_cli(monkeypatch, "catalogue", "build")
        assert "differs from the saved snapshot" in capsys.readouterr().err
        assert json.loads(path.read_text()) == old
    else:
        assert run_cli(monkeypatch, "catalogue", "build") == 0
        assert json.loads(path.read_text()) == old | {"max_distance_km": 9.0}
        assert run_cli(monkeypatch, "prefetch", *MONTH) == 0


def test_full_catalogue_keeps_places_and_admins_separate(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    _all_countries(local.parent)
    assert run_cli(monkeypatch, *LOCAL) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["version"], data["archive"]) == (2, "allCountries.zip")
    assert data["administrative_by_code"] == {"ADM1": 1}
    assert (data["matched_towns"], data["candidate_cells"]) == (4, 2)
    assert data["unmatched_towns"] == {"outside_archive": 1}
    root = local / EUROPE
    with (root / "administrative.csv").open() as stream:
        (division,) = csv.DictReader(stream)
    assert (division["location_id"], division["feature_code"], division["admin1_code"]) == ("7", "ADM1", "08")
    with (root / "evidence.csv").open() as stream:
        places = {row["location_id"]: row for row in csv.DictReader(stream)}
    assert set(places) == {"1", "2", "3", "4", "6"}
    assert [places["1"][f"admin{level}_code"] for level in range(1, 5)] == ["08", "IM", "008055", "04"]
    assert [places["1"][k] for k in ("elevation_m", "dem_m", "timezone", "modification_date")] == [
        "15",
        "22",
        "Europe/Rome",
        "2025-01-01",
    ]
    assert places["1"]["cell_id"] == places["2"]["cell_id"] == places["3"]["cell_id"]
    assert (places["2"]["population"], places["3"]["feature_code"]) == ("17", "PPLX")
    assert [t.name for t in read_shortlist(root / "towns.csv")] == ["Sanremo", "Hamlet", "Neighbourhood", "Island"]
    assert {c.location_id for c in read_shortlist(root / "cells.csv")} == {
        places["1"]["cell_id"],
        places["6"]["cell_id"],
    }
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--country", "IT", "--country", "FR") == 0
    plan = json.loads(capsys.readouterr().out)
    assert (plan["towns"], plan["cells"], plan["missing"], plan["requests"]) == (3, 1, 31, 1)
    (root / "administrative.csv").write_text("truncated")
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "catalogue", "stats")
    assert "modified exports" in capsys.readouterr().err


def test_cities500_upgrade_preserves_backup_and_existing_cell_weather(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    previous = json.loads(capsys.readouterr().out)
    requests = []

    def serve(request):
        requests.append(request)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(serve))
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--country", "IT", "--start-download") == 0
    capsys.readouterr()
    _all_countries(local.parent)
    assert run_cli(monkeypatch, "catalogue", "build") == 0
    assert json.loads(capsys.readouterr().out) == previous
    for _ in range(2):
        assert run_cli(monkeypatch, *LOCAL, "--upgrade") == 0
        assert json.loads(capsys.readouterr().out)["archive"] == "allCountries.zip"
    backup = local / "catalogue-europe-cities500"
    assert (backup / "cities500.zip").read_bytes() == (local.parent / "cities500.zip").read_bytes()
    assert json.loads((backup / "scope.json").read_text())["exports"] == previous["exports"]
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--country", "IT", "--country", "FR", "--start-download") == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["towns"], result["cached"], result["requests"]) == (3, 31, 0)
    assert len(requests) == 1


def test_failed_upgrade_leaves_original_intact(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    original = json.loads(capsys.readouterr().out)
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *LOCAL, "--upgrade")
    with ZipFile(local.parent / "allCountries.zip", "w") as archive:
        archive.writestr("allCountries.txt", "1\tBroken\t\t\t42\t9\tP\tPPL\tIT\n")
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *LOCAL, "--upgrade")
    assert "Incomplete allCountries" in capsys.readouterr().err
    _all_countries(local.parent)
    rename = Path.rename

    def fail_publish(path, target):
        if target.name == EUROPE and path.name != "catalogue-europe-cities500":
            msg = "Failed to publish"
            raise OSError(msg)
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", fail_publish)
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *LOCAL, "--upgrade")
    assert "Failed to publish" in capsys.readouterr().err
    assert run_cli(monkeypatch, "catalogue", "stats") == 0
    assert json.loads(capsys.readouterr().out) == original
    assert list(local.iterdir()) == [local / EUROPE]


@pytest.mark.parametrize(("flags", "limit"), [((), 8), (("--concurrency", "2"), 2), (("--concurrency", "1"), 1)])
def test_cli_bounds_concurrent_requests_and_merges_periods(local, monkeypatch, capsys, flags, limit) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    monkeypatch.setattr("sunward.features.explorer.adapters.gaps._TILE_LENGTH", timedelta(days=3))
    full = asyncio.Event()
    active = peak = 0
    finished = []

    async def serve(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        if active == limit:
            full.set()
        async with asyncio.timeout(3):
            await full.wait()
        finished.append(request.url.params["start_date"])
        active -= 1
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(serve))
    command = ("prefetch", *MONTH, "--country", "IT", "--start-download", *flags)
    assert run_cli(monkeypatch, *command) == 0
    result = json.loads(capsys.readouterr().out)
    assert peak == result["concurrency"] == limit
    assert (result["written"], result["attempts"], result["retries"]) == (31, 11, 0)
    assert finished[0] == f"2025-12-{1 + (limit - 1) * 3:02d}"
    assert run_cli(monkeypatch, *command) == 0
    assert json.loads(capsys.readouterr().out)["cached"] == result["written"]
    assert len(ParquetCache(local, DATASET).files()) == 1


def test_prefetch_eta_tracks_recent_saved_days_after_resume(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    jobs = Mock()
    monkeypatch.setattr("sunward.adapters.inbound.cli.discovery.Jobs", Mock(return_value=jobs))
    # Prior attempts are cumulative. The current run saves ten days, stalls, then resumes.
    samples = [31, *([21] * 13), 20, 0]
    ticks = [0, 5, 10, *range(15, 71, 5), 75, 80]
    monkeypatch.setattr("sunward.adapters.inbound.cli.discovery.monotonic", Mock(side_effect=ticks))
    jobs.wait.side_effect = [*([False] * len(samples)), True]
    jobs.status.side_effect = [
        *({"remaining": remaining, "attempts": 1000 + i} for i, remaining in enumerate(samples)),
        {"state": "complete", "written": 31, "remaining": 0, "attempts": 1015, "retries": 0, "message": ""},
    ]
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--country", "IT", "--start-download") == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["state"] == "complete"
    assert not ParquetCache(local, DATASET).files()
    lines = output.err.splitlines()[1:]
    assert lines[0] == "31 cell-days remaining, 1,000 attempts, ETA pending."
    assert lines[1] == "21 cell-days remaining, 1,001 attempts, 1 cell-days/s, ETA 00:00:21."
    assert lines[2].endswith("ETA 00:00:32.")
    assert lines[-3].endswith("ETA pending.")
    assert lines[-2].endswith("<1 cell-days/s, ETA 00:20:00.")
    assert lines[-1].endswith("ETA 00:00:00.")


def test_configured_cache_shared_by_catalogue_prefetch_and_explorer(local, monkeypatch, capsys) -> None:
    custom = local.parent / "custom cache"
    monkeypatch.setenv("SUNWARD_CACHE_DIR", str(custom))
    assert run_cli(monkeypatch, *LOCAL) == 0
    assert (custom / EUROPE / "scope.json").is_file()
    assert not local.exists()
    assert run_cli(monkeypatch, "catalogue", "stats") == 0
    capsys.readouterr()
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--dry-run") == 0
    assert json.loads(capsys.readouterr().out)["state"] == "preview"
    launch = Mock(return_value=0)
    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    assert run_cli(monkeypatch, "explore") == 0
    settings = launch.call_args.args[0]
    assert settings.cache == custom
    assert settings.geonames_dir == custom / EUROPE
    monkeypatch.setenv("SUNWARD_CACHE_DIR", " ")
    assert run_cli(monkeypatch, "catalogue", "stats", "--cache-dir", str(custom)) == 0


def test_refresh_redownloads_only_geonames_and_reuses_weather(local, monkeypatch, capsys) -> None:
    _all_countries(local.parent)
    assert run_cli(monkeypatch, *LOCAL) == 0
    original = json.loads(capsys.readouterr().out)
    with monkeypatch.context() as weather:
        mock_http(weather, httpx.MockTransport(lambda request: httpx.Response(200, json=response(request))))
        assert run_cli(weather, "prefetch", *MONTH, "--country", "IT", "--start-download") == 0
    capsys.readouterr()
    requests = []

    def serve(request):
        assert request.url.host == "download.geonames.org"
        name = request.url.path.split("/")[-1]
        requests.append(name)
        return httpx.Response(200, content=(local.parent / name).read_bytes())

    mock_http(monkeypatch, httpx.MockTransport(serve))
    monkeypatch.setenv("SUNWARD_GEONAMES", "unused")
    monkeypatch.setenv("SUNWARD_CACHE_DIR", str(local))
    info = local.parent / "countryInfo.txt"
    previous = local / "catalogue-europe-previous" / "scope.json"
    for _ in range(2):
        info.write_text(info.read_text() + "# refreshed\n")
        before = datetime.now(UTC)
        assert run_cli(monkeypatch, "catalogue", "refresh") == 0
        result = json.loads(capsys.readouterr().out)
        retrieved = datetime.fromisoformat(result["downloaded_at"])
        assert before <= retrieved <= datetime.now(UTC)
        assert result["date"] == retrieved.date().isoformat()
        assert result["country_info_sha256"] != original["country_info_sha256"]
        assert json.loads(previous.read_text())["country_info_sha256"] == original["country_info_sha256"]
        original = result
        assert result["archive"] == "allCountries.zip"
        assert run_cli(monkeypatch, "catalogue", "stats") == 0
        assert json.loads(capsys.readouterr().out) == result
    assert run_cli(monkeypatch, "catalogue", "build") == 0
    assert json.loads(capsys.readouterr().out) == result
    assert requests == ["allCountries.zip", "countryInfo.txt"] * 2
    assert run_cli(monkeypatch, "prefetch", *MONTH, "--country", "IT") == 0
    assert json.loads(capsys.readouterr().out)["state"] == "complete"


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("download", "Cannot download GeoNames"),
        ("parse", "Expected a GeoNames allCountries.zip"),
        ("publish", "Failed to publish"),
    ],
)
def test_failed_refresh_keeps_catalogue_usable(local, monkeypatch, capsys, failure, message) -> None:
    _all_countries(local.parent)
    assert run_cli(monkeypatch, *LOCAL) == 0
    original = json.loads(capsys.readouterr().out)

    def serve(request):
        name = request.url.path.split("/")[-1]
        if failure == "download" and name == "countryInfo.txt":
            return httpx.Response(503)
        if failure == "parse" and name == "allCountries.zip":
            return httpx.Response(200, content=b"broken")
        return httpx.Response(200, content=(local.parent / name).read_bytes())

    mock_http(monkeypatch, httpx.MockTransport(serve))
    previous = local / "catalogue-europe-previous" / "scope.json"
    if failure == "publish":
        assert run_cli(monkeypatch, "catalogue", "refresh") == 0
        original = json.loads(capsys.readouterr().out)
        prior = previous.read_bytes()
    rename = Path.rename

    def fail_publish(path, target):
        if target.name == EUROPE and path.name != "catalogue-europe-previous":
            msg = "Failed to publish"
            raise OSError(msg)
        return rename(path, target)

    if failure == "publish":
        monkeypatch.setattr(Path, "rename", fail_publish)
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "catalogue", "refresh")
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert message in capsys.readouterr().err
    assert run_cli(monkeypatch, "catalogue", "stats") == 0
    assert json.loads(capsys.readouterr().out) == original
    if failure == "publish":
        assert previous.read_bytes() == prior


def test_refresh_protects_unmanaged_backup(local, monkeypatch, capsys) -> None:
    _all_countries(local.parent)
    assert run_cli(monkeypatch, *LOCAL) == 0
    previous = local / "catalogue-europe-previous"
    previous.mkdir()
    notes = previous / "notes"
    notes.write_text("keep")
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "catalogue", "refresh")
    assert "Unexpected files" in capsys.readouterr().err
    assert notes.read_text() == "keep"


def test_refresh_rejects_concurrent_writer(local, monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.setattr("fcntl.flock", Mock(side_effect=BlockingIOError))
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "catalogue", "refresh")
    assert "already running" in capsys.readouterr().err
    assert not list(local.iterdir())


def test_auto_prefetch_is_offline_until_started_and_backs_off_on_retry(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    calls = []

    def serve(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(serve))
    command = ("prefetch", *MONTH, "--country", "IT", "--concurrency", "auto")
    assert run_cli(monkeypatch, *command, "--dry-run") == 0
    assert json.loads(capsys.readouterr().out)["concurrency"] == "auto"
    assert not ParquetCache(local, DATASET).directory.exists()
    assert not calls
    monkeypatch.setattr("sunward.adapters.inbound.cli.discovery._PROGRESS_SECONDS", 0.02)
    assert run_cli(monkeypatch, *command, "--start-download") == 0
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert (result["concurrency"], result["concurrency_limit"], result["retries"]) == ("auto", 4, 1)
    assert (result["state"], result["written"], len(calls)) == ("complete", 31, 2)
    assert "auto limit 4" in output.err
    assert run_cli(monkeypatch, *command, "--start-download") == 0
    assert json.loads(capsys.readouterr().out)["cached"] == result["written"]
    assert len(calls) == result["attempts"]


def test_auto_increases_window_for_slow_fetches_without_duplicate_days(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    monkeypatch.setattr("sunward.features.explorer.adapters.gaps._TILE_LENGTH", timedelta(days=1))
    # Advance a synthetic clock only while the worker is awaiting archive responses.
    now = 0
    calls = []

    async def serve(request):
        nonlocal now
        calls.append(request.url.params["start_date"])
        now += 1
        return httpx.Response(200, json=response(request))

    monkeypatch.setattr("sunward.features.explorer.adapters.jobs.perf_counter", lambda: now)
    mock_http(monkeypatch, httpx.MockTransport(serve))
    command = ("prefetch", *MONTH, "--country", "IT", "--concurrency", "auto", "--start-download")
    assert run_cli(monkeypatch, *command) == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["concurrency_limit"], result["written"], result["attempts"]) == (16, 31, 31)
    assert sorted(calls) == [f"2025-12-{day:02d}" for day in range(1, 32)]
    assert len(ParquetCache(local, DATASET).files()) == 1
