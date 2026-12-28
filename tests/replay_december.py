"""Opt-in acceptance on the real December study. Run from the repository root."""

import asyncio
import csv
import json
from os import getenv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx
import pytest

from sunward.bootstrap.explorer import build_app
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.runtime_configuration.application.dtos import AppSettings
from tests.unit.test_pilot_failures import run_cli

STUDY = Path(".sunward-cache/discovery-europe-no-fr-es-december")
DATASET = "ifs-europe-no-fr-es-december"
SOURCE = "https://meteo.tuks.cz/v1/archive"
REVISION = "tuks-ifs-observed-2026-12-17"
REFERENCE = "ecmwf_ifs:o1280:656:57"
CELL_COUNT = 30401
TOWN_COUNT = 77099
CELL_DAYS = 8481879
PERFECT_SCORE = 100
LONG_WINDOW = 9
TIED_TOWNS = 2148
PASSING_TOWNS = 5909


@pytest.fixture
def offline(monkeypatch) -> list[str]:
    attempts: list[str] = []

    def intercept(_transport, request):
        attempts.append(str(request.url))
        msg = "Offline replay"
        raise httpx.ConnectError(msg, request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", intercept)
    monkeypatch.delenv("OPEN_METEO_BASE_URL", raising=False)
    return attempts


def test_transport_detects_attempt(offline) -> None:
    with pytest.raises(httpx.ConnectError, match="Offline replay"):
        httpx.get("https://archive.invalid/v1/archive")
    assert offline == ["https://archive.invalid/v1/archive"]


def test_study_inputs() -> None:
    cache = ParquetCache(STUDY.parent, DATASET)
    scope = json.loads((STUDY / "scope.json").read_text())
    audit = json.loads((STUDY / "analysis/cache-audit.json").read_text())
    marker = json.loads((cache.directory / "grid-archive.json").read_text())
    assert marker == {"source": SOURCE, "grid": "ecmwf_ifs:o1280", "archive_revision": REVISION}
    assert (scope["model"], scope["max_distance_km"], scope["archive_bounds"]) == ("ecmwf_ifs", 25, [27, -32, 82, 60])
    assert scope["cities_sha256"] == "6083a3621e21cfbfaddcae58afdbca580d363a2e87aee452c83438c815a988aa"
    assert scope["country_info_sha256"] == "79f8f59ea01cbb40438bf1856dd6c2ff201f03f8fc72d0530b2646aaf603ef04"
    assert marker.items() <= audit.items()
    assert audit["dataset"] == DATASET
    assert audit["cached_days"] == CELL_DAYS
    with (STUDY / "cells.csv").open() as stream:
        cells = {r["location_id"] for r in csv.DictReader(stream)}
    with (STUDY / "evidence.csv").open() as stream:
        towns = {r["location_id"]: r["cell_id"] for r in csv.DictReader(stream) if r["status"] == "matched"}
    assert towns["3167777"] == towns["3166848"] == REFERENCE
    assert len(towns) == TOWN_COUNT
    assert set(towns.values()) == cells
    assert len(cells) == len(cache.files()) == CELL_COUNT


def keyed(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    data = {(r["window_years"], r["location_id"]): r for r in rows}
    assert len(data) == len(rows) == CELL_COUNT * 2
    return data


def test_cli_replay(monkeypatch, offline) -> None:
    Path(".tmp").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=".tmp") as work:
        target = Path(work) / "replay.csv"
        assert (
            run_cli(
                monkeypatch,
                "compare-history",
                str(STUDY / "cells.csv"),
                "--cache-dir",
                str(STUDY.parent),
                "--dataset",
                DATASET,
                "--end-year",
                "2025",
                "--window-years",
                "9",
                "--window-years",
                "5",
                "--reference-id",
                REFERENCE,
                "--rank-by",
                "pleasant-winter-days",
                "--reliability",
                "12",
                "--csv",
                str(target),
            )
            == 0
        )
        assert offline == []
        expected = keyed(STUDY / "analysis/december-reliability.csv")
        actual = keyed(target)
        assert expected.keys() == actual.keys()
        for key, row in actual.items():
            assert row == expected[key], key


def test_real_status(offline) -> None:
    async def read_status() -> None:
        app = build_app(AppSettings(), december_study=True)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=AppSettings().origin) as client:
            assert (await client.get("/api/status")).json() == {"sanremo": True}

    asyncio.run(read_status())
    assert offline == []


@pytest.fixture
def study_geonames() -> Path | None:
    raw = getenv("SUNWARD_STUDY_GEONAMES")
    return Path(raw) if raw else None


def test_web_replay(offline, study_geonames) -> None:
    app = build_app(AppSettings(), december_study=True, geonames=study_geonames)

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=AppSettings().origin) as client:
            start = monotonic()
            cold = await client.get("/api/results")
            elapsed = monotonic() - start
            start = monotonic()
            warm = await client.get("/api/results")
            assert cold.json() == warm.json()
            print(f"cold={elapsed:.3f}s warm={monotonic() - start:.3f}s size={len(warm.content)}")  # noqa: T201 - replay timing
            expected = keyed(STUDY / "analysis/december-reliability.csv")
            for years in (9, 5):
                seen = set()
                observed = set()
                sample = (await client.get(f"/api/results?years={years}&name=Sanremo")).json()
                sanremo = next(r for r in sample["rows"] if r["id"] == "3167777")
                detail = (await client.get(f"/api/details/{sample['result']}/3167777")).json()
                assert detail["check"]["dates"] == [["2025-12-01", "2025-12-31"]]
                assert detail["weather"]["0"]["reading"]["value"] == sanremo["value"]
                assert sanremo["value"] * years == pytest.approx({9: 11, 5: 6}[years])
                ranked = 30284
                for offset in range(0, TOWN_COUNT, 500):
                    reply = await client.get(f"/api/results?years={years}&limit=500&offset={offset}&sort=name")
                    data = reply.json()
                    assert (data["total"], data["cells"], data["ranked"]) == (TOWN_COUNT, CELL_COUNT, ranked)
                    for row in data["rows"]:
                        key = (str(years), row["cell"])
                        observed.add(key)
                        match = expected[key]
                        assert row["id"] not in seen
                        seen.add(row["id"])
                        assert row["rank"] == (int(match["rank"]) if match["rank"] else None)
                        assert row["days"] == int(match["valid_days"])
                        assert row["occurrences"] == int(match["eligible_periods"])
                        assert row["zero_daylight"] == int(match["zero_daylight_days"])
                        annual = json.loads(match["yearly_totals"])
                        assert row["summary"]["annual"] == [annual.get(str(y)) for y in range(2026 - years, 2026)]
                        if match["value"]:
                            assert row["value"] == pytest.approx(float(match["value"]), abs=0.00000051)
                        else:
                            assert row["value"] is None
                assert len(seen) == TOWN_COUNT
                assert observed == {key for key in expected if key[0] == str(years)}

    asyncio.run(verify())
    assert offline == []


def test_mandatory_december_rule(offline, study_geonames) -> None:
    app = build_app(AppSettings(), december_study=True, geonames=study_geonames)
    rule = {
        "metric": {"measure": {"key": "pleasant_winter_days"}, "statistic": {"method": "frequency", "target": 2}},
        "operator": ">=",
        "target": 50,
        "importance": "mandatory",
    }

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=AppSettings().origin) as client:
            for years, passed, towns, failed in [(9, 2405, 5909, 27879), (5, 2486, 6065, 27798)]:
                params = {"years": years, "rules": json.dumps([rule])}
                response = await client.get("/api/results", params=params)
                body = response.json()
                assert body["counts"]["eligible"] == {"cells": passed, "towns": towns}
                assert body["total"] == towns
                assert body["counts"]["near_miss"]["cells"] == failed
                assert body["counts"]["insufficient"]["cells"] == CELL_COUNT - passed - failed
                miss = await client.get("/api/results", params={**params, "name": "Sanremo", "category": "near_miss"})
                town = miss.json()["rows"][0]
                assert town["assessment"]["outcomes"][0]["hits"] == {9: 4, 5: 2}[years]
                assert town["preference_rank"] is None

    asyncio.run(verify())
    assert offline == []


def test_relative_december_preferences(offline, study_geonames) -> None:
    settings = AppSettings()
    marker = ParquetCache(settings.cache, DATASET).directory
    stamp = marker.stat().st_mtime_ns

    def preference(measure, operator, method, weight="medium"):
        return {
            "metric": {"measure": {"key": measure}, "statistic": {}},
            "operator": operator,
            "target": 0,
            "importance": weight,
            "comparison": method,
        }

    async def verify() -> None:
        app = build_app(settings, december_study=True, geonames=study_geonames)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=settings.origin) as client:
            results = {}
            required = {
                "metric": {"measure": {}, "statistic": {"method": "frequency"}},
                "operator": ">=",
                "target": 50,
                "importance": "mandatory",
            }
            for method in ("means", "wins"):
                rules = [
                    required,
                    preference("sunshine_hours", ">", method),
                    preference("precipitation_mm", "<", method),
                ]
                for years, eligible in [(9, 5909), (5, 6065)]:
                    params = {"years": years, "rules": json.dumps(rules), "sort": "preference", "limit": 500}
                    perfect = []
                    for offset in range(0, eligible, 500):
                        reply = (await client.get("/api/results", params={**params, "offset": offset})).json()
                        assert reply["total"] == eligible
                        assert reply["reference"]["id"] == "3167777"
                        perfect.extend(r for r in reply["rows"] if r["assessment"]["score"] == PERFECT_SCORE)
                        if reply["rows"][-1]["preference_rank"] != 1:
                            break
                    keys = [(r["name"].casefold(), r["id"]) for r in perfect]
                    assert sorted(keys) == keys
                    assert {r["preference_rank"] for r in perfect} == {1}
                    results[years, method] = {r["cell"] for r in perfect}
                    if years == LONG_WINDOW and method == "means":
                        assert len(keys) == TIED_TOWNS
                        await _replay_map(client, reply)
                        manual = (await client.get("/api/results", params={**params, "sort": "rank"})).json()
                        assert all(
                            (r["preference_rank"] == 1) == (r["cell"] in results[years, method]) for r in manual["rows"]
                        )
            for years, expected in [(9, (966, 1037, 908)), (5, (814, 1077, 733))]:
                a, b = results[years, "means"], results[years, "wins"]
                assert (len(a), len(b), len(a & b)) == expected
            rules[1]["importance"] = "high"
            changed = await client.get(
                "/api/results", params={"years": 9, "rules": json.dumps(rules), "sort": "preference"}
            )
            assert changed.json()["total"] == PASSING_TOWNS
        restarted = build_app(settings, december_study=True, geonames=study_geonames)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted), base_url=settings.origin) as client:
            again = await client.get(changed.request.url)
            assert again.json()["rows"] == changed.json()["rows"]

    asyncio.run(verify())
    assert marker.stat().st_mtime_ns == stamp
    assert offline == []


async def _replay_map(client: httpx.AsyncClient, reply: dict) -> None:
    for layer, bounds in [
        ("region", [-90, -180, 90, 180]),
        ("cell", [43, 7, 44, 9]),
        ("town", [-90, -180, 90, 180]),
    ]:
        start = monotonic()
        mapped = await client.get(
            "/api/map/" + reply["result"],
            params={"bounds": bounds, "layer": layer, "colour": "score"},
        )
        body = mapped.json()
        print(  # noqa: T201 - replay evidence
            f"{layer}: {len(mapped.content)} bytes {monotonic() - start:.3f}s "
            f"points={len(body['points'])} cells={body['cells']}"
        )
        assert len(body["points"]) <= body["limit"]
        if layer == "region":
            assert (body["towns"], body["cells"]) == (5909, 2405)
            assert sum(p["count"] + p["missing"] for p in body["points"]) == body["cells"]
