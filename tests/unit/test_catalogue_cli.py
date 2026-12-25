import asyncio
import csv
import json
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest

from sunward.bootstrap.explorer import Settings, build_app
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import IFS_MODEL
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.catalogue import EUROPE
from sunward.features.explorer.adapters.europe import DATASET
from sunward.features.explorer.domain.downloads import ENDPOINT
from tests.unit.test_archive_cli import mock_http
from tests.unit.test_explorer_jobs import response
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli, unexpected_request

MONTH = ("--month", "2025-12")
LOCAL = ("catalogue", "build", "--geonames", ".", "--catalogue-date", "2025-01-01")


@pytest.fixture
def local(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SUNWARD_GEONAMES", raising=False)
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
    assert data["state"] == "preview"
    assert not ParquetCache(local, DATASET).directory.exists()
    assert run_cli(monkeypatch, "prefetch", "--country", "fr", "--country", "IT", *MONTH, "--dry-run") == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["towns"], data["cells"], data["missing"], data["requests"]) == (2, 1, 31, 1)


def test_build_from_geonames_once(local, monkeypatch, capsys) -> None:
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
    assert requests == ["cities500.zip", "countryInfo.txt"]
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
    for flags in [("--year", "2016"), ("--year", "9999"), (*MONTH, "--country", "xx"), (*MONTH, "--country", "RU")]:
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


def test_partial_download_resumes_only_missing_days(local, monkeypatch, capsys) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    capsys.readouterr()
    calls = []

    def serve(request):
        assert str(request.url.copy_with(query=None)) == ENDPOINT
        calls.append((request.url.params["start_date"], request.url.params["end_date"]))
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
    assert run_cli(monkeypatch, *command) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "complete"
    assert run_cli(monkeypatch, *command) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["cached"], data["missing"], data["requests"]) == (2, 0, 0)
    assert calls == [("2025-01-01", "2025-01-02"), ("2025-01-02", "2025-01-02")]
    assert ParquetCache(local, DATASET).files()


def test_explorer_opens_built_catalogue(local, monkeypatch) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    (local / "index.html").write_text("Sunward")

    def launch(settings: Settings, *, browser: bool) -> int:
        assert settings.dataset == DATASET
        assert not browser

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=build_app(settings)), base_url=settings.origin
            ) as client:
                data = (await client.get("/api/results?reference=")).json()
                assert data["excluded"] == []
                assert (data["total"], data["cells"]) == (3, 2)
                assert data["catalogue"]["restricted"] is False
                assert data["catalogue"]["cutoff"] == pytest.approx(9.0)
                assert data["catalogue"]["date"] == "2025-01-01"

        asyncio.run(verify())
        return 0

    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    assert run_cli(monkeypatch, "explore", "--assets", str(local), "--workspace", "personal", "--no-browser") == 0


def test_december_replay_keeps_historical_exclusions(local, monkeypatch) -> None:
    assert run_cli(monkeypatch, *LOCAL) == 0
    (local / "index.html").write_text("Sunward")

    def launch(settings: Settings, *, browser: bool) -> int:
        assert settings.dataset == "ifs-europe-no-fr-es-december"
        assert not browser

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=build_app(settings)), base_url=settings.origin
            ) as client:
                data = (await client.get("/api/results?reference=")).json()
                assert data["excluded"] == ["ES", "FR"]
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
            "--workspace",
            "personal",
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
