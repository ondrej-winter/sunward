import asyncio
import json
from datetime import date
from http import HTTPStatus
from threading import Event

import httpx
import pytest

from sunward.bootstrap.explorer import Settings, build_app
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import IFS_MODEL, UNITS, ArchiveResult, Location
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.domain.calendar import DECEMBER
from sunward.features.explorer.domain.measures import Reading
from tests.unit.test_archive_cli import mock_http
from tests.unit.test_explorer_jobs import response as archive_response


@pytest.fixture
def study(tmp_path) -> Settings:
    return two_towns(tmp_path)


def two_towns(tmp_path) -> Settings:
    (tmp_path / "index.html").write_text("Sunward")
    directory = tmp_path / "discovery-europe-no-fr-es-december"
    directory.mkdir()
    cell = "ecmwf_ifs:o1280:656:57"
    (directory / "cells.csv").write_text(f"location_id,name,latitude,longitude\n{cell},Test,43.83128,7.760968\n")
    (directory / "evidence.csv").write_text(
        "location_id,name,latitude,longitude,country_code,feature_code,cell_id,distance_km,status\n"
        f"3166848,Seborga,43.8273,7.69585,IT,PPLA3,{cell},5.242,matched\n"
        f"3167777,Sanremo,43.81725,7.7772,IT,PPLA3,{cell},2.032,matched\n"
        "333,Unknown,70,80,RU,PPL,,,outside_archive\n"
    )
    settings = Settings(assets=tmp_path, cache=tmp_path, workspace=tmp_path / "personal")
    cache = ParquetCache(tmp_path, settings.dataset)
    with cache.lock_import():
        cache.bind_grid("https://meteo.tuks.cz/v1/archive", "tuks-ifs-observed-2026-12-17", model=IFS_MODEL)
    return settings


def test_december_paging_and_invalidation(study) -> None:
    app = build_app(study)

    async def exercise() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results?years=9&limit=1")
            assert response.status_code == HTTPStatus.OK
            result = response.json()
            assert result["total"] == len(["Sanremo", "Seborga"])
            assert result["cells"] == 1
            assert result["ranked"] == 0
            assert result["rows"][0]["id"] == "3167777"
            assert result["rows"][0]["rank"] is None
            assert result["rows"][0]["value"] is None
            page = (await client.get("/api/results?years=9&limit=1&offset=1")).json()
            assert page["result"] == result["result"]
            assert page["rows"][0]["id"] == "3166848"
            assert (await client.get("/api/results?limit=-1")).is_error
            marker = ParquetCache(study.cache, study.dataset).directory / "grid-archive.json"
            marker.write_text(json.dumps({**json.loads(marker.read_text()), "archive_revision": "changed"}))
            assert (await client.get("/api/results?years=9")).status_code == HTTPStatus.CONFLICT

    asyncio.run(exercise())


def test_missing_study(tmp_path) -> None:
    (tmp_path / "index.html").write_text("Sunward")
    settings = Settings(assets=tmp_path, cache=tmp_path, workspace=tmp_path / "personal")
    app = build_app(settings)

    async def exercise() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=settings.origin) as client:
            response = await client.get("/api/results")
            assert response.status_code == HTTPStatus.CONFLICT
            assert "missing" in response.json()["detail"].lower()

    asyncio.run(exercise())


def test_snapshot_refresh(study) -> None:
    data = study.cache / "discovery-europe-no-fr-es-december" / "evidence.csv"
    app = build_app(study)

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results?name=sanREMO")
            assert response.json()["total"] == 1
            prev = response.json()["result"]
            text = data.read_text()
            data.write_text(text.replace("Sanremo", "New name"))
            updated = (await client.get("/api/results?sort=name&name=sanREMO")).json()
            assert updated["result"] != prev
            assert updated["rows"] == []
            assert (await client.get("/api/results?years=11")).is_error
            data.write_text(text.replace("656:57", "656:56"))
            assert (await client.get("/api/results")).status_code == HTTPStatus.CONFLICT

    asyncio.run(verify())


def test_date_preview_and_applied_dates(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            for query, period_days, occurrences in [
                ("month=12&month=1&continuous=true", 496, 8),
                ("month=1&month=12&part=1", 279, 9),
                ("start=12-20&end=01-05&first=2021&last=2025", 68, 4),
                ("start=02-29&end=02-29", 2, 2),
                ("start=2024-02-29&end=2024-02-29&fixed=true", 1, 1),
                ("month=12&month=1&month=2&continuous=true&first=2025&last=2025", 0, 0),
            ]:
                response = await client.get("/api/preview?" + query)
                assert response.is_success
                preview = response.json()
                applied = (await client.get("/api/results?" + query)).json()
                assert applied["calendar"] == preview
                part = preview["groups"][preview["part"]]
                assert part["days"] == period_days
                assert len(part["periods"]) == occurrences
            assert (await client.get("/api/preview?start=03-40&end=12-01")).is_error
            assert (await client.get("/api/results?part=44")).is_error

    asyncio.run(verify())


def test_measure_options_and_user_expression(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/measures")
            assert response.is_success
            assert response.json()["definitions"]["precipitation_mm"]["unit"] == "mm"
            config = {"key": "combined_days", "conditions": [{"field": "rain", "operator": "<", "threshold": 1}]}
            response = await client.get("/api/results", params={"measure": json.dumps(config)})
            assert response.is_success
            assert response.json()["measure"]["conditions"] == config["conditions"]
            row = response.json()["rows"][0]
            assert row["missing_dates"] == 9 * 31
            assert row["missing_inputs"] == 0
            assert (await client.get("/api/results", params={"measure": '{"key":"invalid"}'})).is_error

    asyncio.run(verify())


def test_statistics_api(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results", params={"stat": '{"method":"frequency","target":3}'})
            assert response.json()["stat"]["method"] == "frequency"
            assert response.json()["rows"][0]["summary"]["annual"] == [None] * 9
            assert (await client.get("/api/results", params={"stat": '{"method":"unsupported"}'})).is_error

    asyncio.run(verify())


def test_partial_summary_unranked(study) -> None:
    cache = ParquetCache(study.cache, study.dataset)
    cell = IfsCell(656, 57)
    point = Location(cell.cell_id, "Sanremo", *cell.centre)
    rows: dict[date, dict[str, float | None]] = {
        date(year, 12, 1): dict.fromkeys(UNITS, 0.0) for year in range(2021, 2025)
    }
    with cache.lock_import():
        cache.save(
            point,
            "https://meteo.tuks.cz/v1/archive",
            ArchiveResult(cell.centre, [], dict(UNITS), rows, [], [], len(rows)),
        )

    async def verify() -> None:
        app = build_app(study)
        params = {"years": 5, "start": "12-01", "end": "12-01", "measure": '{"key":"precipitation_mm"}'}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results", params=params)
            row = response.json()["rows"][0]
            assert (row["value"], row["occurrences"], row["rank"]) == (0, 4, None)

    asyncio.run(verify())


def test_unknown_requirements_and_preferences(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        rule = {
            "metric": {"measure": {"key": "sunshine_hours"}, "statistic": {}},
            "operator": ">",
            "target": 0,
            "importance": "mandatory",
        }
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results", params={"rules": json.dumps([rule])})
            assert response.json()["counts"]["insufficient"] == {"cells": 1, "towns": 2}
            assert response.json()["rows"] == []
            rule["importance"] = "critical"
            response = await client.get("/api/results", params={"rules": json.dumps([rule])})
            town = response.json()["rows"][0]
            assert town["assessment"]["status"] == "eligible"
            assert town["preference_rank"] is None
            assert town["assessment"]["score"] is None

    asyncio.run(verify())


def test_sort_does_not_change_preference_ranks(study, monkeypatch) -> None:
    directory = study.cache / "discovery-europe-no-fr-es-december"
    other = "ecmwf_ifs:o1280:656:58"
    with (directory / "cells.csv").open("a") as out:
        out.write(f"{other},Other,43.83128,7.897\n")
    with (directory / "evidence.csv").open("a") as out:
        out.write(f"100,Another,43.82,7.9,IT,PPL,{other},1,matched\n")

    def read(_cache, locations, periods, measures):
        return {
            (loc.location_id, p, m): Reading(1 if loc.location_id == other else 2, p.days, 0, 0, 0)
            for loc in locations
            for p in set(periods)
            for m in measures
        }

    monkeypatch.setattr("sunward.features.explorer.adapters.study.observe", read)

    async def verify() -> None:
        app = build_app(study)
        first = {"metric": {"measure": {}, "statistic": {}}, "operator": ">=", "target": 2, "importance": "high"}
        second = {**first, "operator": "<", "importance": "low"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:

            async def order(sort):
                response = await client.get("/api/results", params={"rules": json.dumps([first, second]), "sort": sort})
                return [(r["name"], r["preference_rank"], r["assessment"]["score"]) for r in response.json()["rows"]]

            assert await order("preference") == [("Sanremo", 1, 75), ("Seborga", 1, 75), ("Another", 2, 25)]
            first["importance"], second["importance"] = "low", "high"
            assert await order("preference") == [("Another", 1, 75), ("Sanremo", 2, 25), ("Seborga", 2, 25)]
            assert await order("rank") == [("Sanremo", 2, 25), ("Seborga", 2, 25), ("Another", 1, 75)]

    asyncio.run(verify())


def test_reference_independent_of_bounds(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = await client.get("/api/results?bounds=43&bounds=7.6&bounds=44&bounds=7.7")
            data = response.json()
            assert data["reference"]["id"] == "3167777"
            assert (data["total"], data["rows"][0]["id"]) == (1, "3166848")
            assert data["rows"][0]["delta"] is None
            alternate = (await client.get("/api/results?reference=3166848")).json()
            assert alternate["reference"]["name"] == "Seborga"
            assert alternate["total"] == len(["Sanremo", "Seborga"])
            missing = (await client.get("/api/results?reference=gone")).json()
            assert (missing["reference"], missing["total"]) == (None, 2)

    asyncio.run(verify())


def test_best_month_ranks_and_continuous_stay(study, monkeypatch) -> None:
    directory = study.cache / "discovery-europe-no-fr-es-december"
    other = "ecmwf_ifs:o1280:656:58"
    with (directory / "cells.csv").open("a") as out:
        out.write(f"{other},Other,43.83128,7.897\n")
    with (directory / "evidence.csv").open("a") as out:
        out.write(f"100,Another,43.82,7.9,IT,PPL,{other},1,matched\n")

    def read(_cache, locations, periods, measures):
        return {
            (loc.location_id, p, m): Reading(
                1 if loc.location_id == other else 2 if p.start.month == DECEMBER else 0, p.days, 0, 0, 0
            )
            for loc in locations
            for p in set(periods)
            for m in measures
        }

    monkeypatch.setattr("sunward.features.explorer.adapters.study.observe", read)

    async def verify() -> None:
        app = build_app(study)
        first = {"metric": {"measure": {}, "statistic": {}}, "operator": ">=", "target": 1, "importance": "high"}
        second = {**first, "target": 2, "importance": "low"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            params = {"rules": json.dumps([first, second]), "sort": "preference", "month": [12, 1]}
            response = (await client.get("/api/results", params=params)).json()
            a, _, b = response["rows"]
            assert (a["choice"]["score"], a["choice"]["winners"], a["preference_rank"]) == (100, [1], 1)
            assert (b["choice"]["score"], b["choice"]["winners"], b["preference_rank"]) == (75, [0, 1], 2)
            mapped = (
                await client.get(
                    "/api/map/" + response["result"],
                    params={"layer": "town", "colour": "score", "bounds": [40, 5, 50, 10]},
                )
            ).json()
            assert [(p["value"], p["winners"]) for p in mapped["points"]] == [(75, [0, 1]), (100, [1]), (100, [1])]
            manual = (await client.get("/api/results", params={**params, "sort": "rank", "part": 0})).json()
            assert manual["rows"][0]["id"] == b["id"]
            grouped = (await client.get("/api/results", params={**params, "continuous": True})).json()
            assert grouped["rows"][0]["choice"] is None
            assert len(grouped["calendar"]["groups"]) == 1

    asyncio.run(verify())


@pytest.mark.parametrize("conflict", [True, False])
def test_one_month_town_check_is_local(study, conflict) -> None:
    cache = ParquetCache(study.cache, study.dataset + "-town-verification")
    source = "https://meteo.tuks.cz/v1/archive"
    town = Location("3167777", "Sanremo", 43.81725, 7.7772)
    cell = IfsCell(656, 58 if conflict else 57)
    rows: dict[date, dict[str, float | None]] = {date(2025, 12, i): dict.fromkeys(UNITS, 0.0) for i in range(1, 32)}
    with cache.lock_import():
        cache.bind_towns(source, model=IFS_MODEL, archive_revision="tuks-ifs-observed-2026-12-17")
        cache.save(town, source, ArchiveResult(cell.centre, [], dict(UNITS), rows, [], [], len(rows)))
    app = build_app(study)

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            search = (await client.get("/api/results")).json()
            key = search["result"]
            sanremo = (await client.get(f"/api/details/{key}/3167777")).json()
            seborga = (await client.get(f"/api/details/{key}/3166848")).json()
            assert (sanremo["town"]["distance"], seborga["town"]["distance"]) == (2.032, 5.242)
            assert seborga["check"] is None
            assert len(seborga["weather"]) >= len(["pleasant", "temperature", "sunshine", "rain"])
            assert sanremo["check"]["returned"] == [cell.cell_id]
            if conflict:
                assert search["total"] == 1
                assert search["reference"] is None
                assert sanremo["weather"] == {}
                assert sanremo["town"]["status"] == "returned_cell_mismatch"
                assert sanremo["result"] is None
            else:
                assert sanremo["check"]["dates"] == [["2025-12-01", "2025-12-31"]]
                assert search["total"] == len(["Seborga", "Sanremo"])
                assert sanremo["weather"] == seborga["weather"]
                assert sanremo["shared"][0]["id"] == "3166848"
            assert (await client.get(f"/api/details/{key}/unknown")).is_error
            assert (await client.get("/api/details/expired/3167777")).is_error

    asyncio.run(verify())


def test_unrelated_town_evidence_is_ignored(study) -> None:
    cache = ParquetCache(study.cache, study.dataset + "-town-verification")
    source = "https://meteo.tuks.cz/v1/archive"
    town = Location("3167777", "Sanremo", 43.81725, 7.7772)
    cell = IfsCell(656, 58)
    rows: dict[date, dict[str, float | None]] = {date(2025, 12, 1): dict.fromkeys(UNITS, 0.0)}
    with cache.lock_import():
        cache.bind_towns(source, model=IFS_MODEL, archive_revision="different")
        cache.save(town, source, ArchiveResult(cell.centre, [], dict(UNITS), rows, [], [], 1))
    app = build_app(study)

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = (await client.get("/api/results")).json()
            assert response["total"] == len(["Sanremo", "Seborga"])
            detail = (await client.get(f"/api/details/{response['result']}/3167777")).json()
            assert detail["check"] is None
            marker = cache.directory / "town-archive.json"
            marker.write_text(marker.read_text().replace("different", "tuks-ifs-observed-2026-12-17"))
            assert (await client.get(f"/api/details/{response['result']}/3167777")).is_error
            assert (await client.get("/api/results")).json()["total"] == 1

    asyncio.run(verify())


def test_map_shared_cell_and_no_sample(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            key = (await client.get("/api/results")).json()["result"]
            url = f"/api/map/{key}"
            params = {"bounds": [42, 7, 44, 8]}
            for layer, count in (("region", 1), ("cell", 1), ("town", 2)):
                reply = await client.get(url, params={**params, "layer": layer})
                data = reply.json()
                assert (data["cells"], data["missing"], data["towns"]) == (1, 1, 2)
                assert len(data["points"]) == count
                assert data["points"][0]["value"] is None
            assert {p["id"] for p in data["points"]} == {"3167777", "3166848"}
            empty = await client.get(url, params={"bounds": [10, 10, 11, 11]})
            assert not empty.json()["points"]
            assert (await client.get(url, params={"bounds": [1, 2]})).is_error
            assert (await client.get("/api/map/missing", params=params)).is_error

    asyncio.run(verify())


@pytest.mark.parametrize(
    ("reference", "candidate", "expected"), [("3167777", "100", -15), ("100", "3167777", 15), ("gone", "100", None)]
)
def test_rain_difference_across_views(study, monkeypatch, reference, candidate, expected) -> None:
    directory = study.cache / "discovery-europe-no-fr-es-december"
    other = "ecmwf_ifs:o1280:656:58"
    with (directory / "cells.csv").open("a") as out:
        out.write(f"{other},Other,43.83128,7.897\n")
    with (directory / "evidence.csv").open("a") as out:
        out.write(f"100,Another,43.82,7.9,IT,PPL,{other},1,matched\n")

    def read(_cache, locations, periods, measures):
        return {
            (loc.location_id, p, m): Reading(40 if loc.location_id == other else 55, p.days, 0, 0, 0)
            for loc in locations
            for p in set(periods)
            for m in measures
        }

    monkeypatch.setattr("sunward.features.explorer.adapters.study.observe", read)

    async def verify() -> None:
        app = build_app(study)
        measure = {"key": "precipitation_mm"}
        rule = {
            "metric": {"measure": measure, "statistic": {}},
            "operator": "<",
            "comparison": "means",
            "target": 0,
            "importance": "high",
        }
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            response = (
                await client.get(
                    "/api/results",
                    params={"measure": json.dumps(measure), "rules": json.dumps([rule]), "reference": reference},
                )
            ).json()
            row = next(r for r in response["rows"] if r["id"] == candidate)
            assert row["delta"] == expected
            assert row["assessment"]["outcomes"][0]["actual"] == expected
            detail = (await client.get(f"/api/details/{response['result']}/{candidate}")).json()
            assert detail["result"]["delta"] == expected
            assert detail["weather"]["0"]["reading"]["value"] == (40 if candidate == "100" else 55)
            mapped = (
                await client.get(
                    "/api/map/" + response["result"],
                    params={"bounds": [40, 5, 50, 10], "colour": "delta", "layer": "town"},
                )
            ).json()
            assert next(p["value"] for p in mapped["points"] if p["id"] == candidate) == expected

    asyncio.run(verify())


def test_workspace_http_and_cache_clear(study, monkeypatch) -> None:
    cache = ParquetCache(study.cache, study.dataset)
    cell = IfsCell(656, 57)
    point = Location(cell.cell_id, "Sanremo", *cell.centre)
    rows: dict[date, dict[str, float | None]] = {date(2025, 12, day): dict.fromkeys(UNITS, 0.0) for day in range(1, 32)}
    with cache.lock_import():
        cache.save(
            point,
            "https://meteo.tuks.cz/v1/archive",
            ArchiveResult(cell.centre, [], dict(UNITS), rows, [], [], len(rows)),
        )

    async def verify() -> None:
        headers = {"origin": study.origin}
        url = "/api/personal/search/trip"
        favourite = "/api/personal/favourite/3167777"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin, headers=headers
        ) as client:
            response = (await client.get("/api/results")).json()
            payload = {
                "version": 1,
                "scoring": "binary-1-2-3-4-v1",
                "area": {"excluded": ["ES", "FR"], "countries": [], "bounds": []},
                "dates": {
                    "kind": "months",
                    "months": [1, 12],
                    "continuous": False,
                    "season": "12,1,2",
                    "from": "12-01",
                    "until": "12-31",
                    "start": "",
                    "end": "",
                    "first": "2017",
                    "last": "2025",
                },
                "part": 1,
                "reference": "3167777",
                "rules": [
                    {
                        "metric": {"measure": {"key": "sunshine_hours"}, "statistic": {}},
                        "comparison": "wins",
                        "frequency": 60,
                        "operator": ">",
                        "target": 0,
                        "importance": "high",
                    }
                ],
                "display": {"measure": response["measure"], "statistic": response["stat"]},
                "category": "eligible",
                "sort": "rank",
                "selected": "3167777",
                "name": "",
                "view": {"center": [14, 48], "zoom": 3, "mode": "auto", "colour": "metric", "shown": False},
                "source": response["catalogue"],
            }
            assert (await client.put(url, json={"label": "Study", "payload": payload})).is_success
            assert (await client.put(favourite, json={"label": "Sanremo", "payload": {}})).is_success
            assert (await client.put("/api/defaults", json={"excluded": ["ES", "FR", "IT"]})).is_success
            assert (await client.put(url, json={"label": "Unknown", "payload": {**payload, "version": 100}})).is_error
        for entry in cache.directory.glob("*.parquet"):
            entry.unlink()
        (cache.directory / "grid-archive.json").unlink()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin, headers=headers
        ) as client:
            items = (await client.get("/api/personal")).json()
            assert [i["label"] for i in items] == ["Sanremo", "Study"]
            data = items[1]["payload"]
            assert data["area"]["excluded"] == ["ES", "FR"]
            assert (data["rules"][0]["frequency"], data["dates"]["months"]) == (60, [1, 12])
            current = (await client.get("/api/results?exclude=FR&exclude=ES")).json()
            assert current["catalogue"] != data["source"]
            assert current["rows"][0]["value"] is None
            assert current["rows"][0]["missing_dates"] > response["rows"][0]["missing_dates"]
            assert (await client.put(url, json={"label": "Changed", "payload": data})).is_success
            newer = {**data, "view": {**data["view"], "future_setting": 42}}
            failed = await client.put(url, json={"label": "Unsupported", "payload": newer})
            assert failed.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            db = Workspace(study.workspace)
            # A second explorer upgrades the item just before this request reaches SQLite.
            put = Workspace.put

            def competing_write(workspace, kind, key, label, saved, *, can_replace=None):  # noqa: PLR0913 - match Workspace.put
                put(db, "search", "trip", "Changed", newer)
                put(workspace, kind, key, label, saved, can_replace=can_replace)

            with monkeypatch.context() as patch:
                patch.setattr(Workspace, "put", competing_write)
                stale = await client.put(url, json={"label": "Old", "payload": data})
            assert stale.status_code == HTTPStatus.CONFLICT
            assert (await client.get("/api/personal")).json()[0]["supported"] is False
            overwrite = await client.put(url, json={"label": "Old", "payload": data})
            assert overwrite.status_code == HTTPStatus.CONFLICT
            assert db.items()[0]["payload"] == newer
            assert (await client.delete(url)).is_success
            assert (await client.delete(favourite)).json() == []

    asyncio.run(verify())


def test_preserve_unreadable_saved_versions(study) -> None:
    db = Workspace(study.workspace)
    db.put("search", "future", "Newer format", {"version": 42})
    db.put("favourite", "deleted", "Missing place", {})

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            records = (await client.get("/api/personal")).json()
            assert records[1]["supported"] is False
            key = (await client.get("/api/results")).json()["result"]
            assert (await client.get(f"/api/details/{key}/deleted")).is_error
            assert db.items()[1]["payload"] == {"version": 42}

    asyncio.run(verify())


def test_estimate_and_decline_leave_cache_unchanged(study) -> None:
    cache = ParquetCache(study.cache, study.dataset)
    before = cache.directory.stat().st_mtime_ns

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin, headers={"origin": study.origin}
        ) as client:
            response = (await client.get("/api/results?month=12&month=1")).json()
            scope = {"result": response["result"], "town": "3166848"}
            estimate = (await client.post("/api/downloads/preview", json=scope)).json()
            assert (estimate["cells"], estimate["missing"], estimate["requests"]) == (1, 558, 10)
            assert estimate["reference"] == "3167777"
            assert (await client.delete("/api/downloads/preview/" + estimate["token"])).is_success
            assert (await client.post("/api/downloads/preview", json={**scope, "town": "unknown"})).is_error
            assert (await client.post("/api/downloads/preview", json={"result": "expired"})).is_error

    asyncio.run(verify())
    assert cache.directory.stat().st_mtime_ns == before


def test_controlled_download_during_new_query(study, monkeypatch) -> None:
    started, release = Event(), Event()
    calls = []

    def handler(request):
        calls.append(request)
        started.set()
        release.wait(5)
        return httpx.Response(200, json=archive_response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))

    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=study.origin, headers={"origin": study.origin}
        ) as client:
            base = "/api/downloads"
            query = "/api/results?month=1&first=2025&last=2025"
            search = (await client.get(query)).json()
            proposal = (await client.post(base + "/preview", json={"result": search["result"]})).json()
            start = base + "/start/" + proposal["token"]
            assert (await client.post(start)).is_success
            assert started.wait(5)
            assert (await client.post(start)).is_error
            assert (await client.get(base + "/status")).json()["state"] == "active"
            other = (await client.get("/api/results?month=2")).json()
            assert other["rows"][0]["value"] is None
            assert (await client.post(base + "/pause")).is_success
            release.set()
            for _ in range(100):
                if (await client.get(base + "/status")).json()["state"] == "complete":
                    break
                await asyncio.sleep(0.01)
            assert (await client.get(base + "/status")).json()["state"] == "complete"
            assert (await client.post(base + "/resume")).is_error
            assert (await client.post(base + "/discard")).json()["state"] == "idle"
            assert (await client.get(query)).json()["rows"][0]["days"] == date(2025, 1, 31).day
            assert (await client.get("/api/results?month=2")).json()["rows"][0]["value"] is None

    asyncio.run(verify())
    assert len(calls) == 1


def test_explicit_town_open_only_one_shared_month(study, monkeypatch) -> None:
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=archive_response(request))

    mock_http(monkeypatch, httpx.MockTransport(handler))

    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=study.origin, headers={"origin": study.origin}
        ) as client:
            base = "/api/downloads"
            query = "/api/results?month=1&first=2025&last=2025"
            for extra in ("&month=2", "", ""):
                search = (await client.get(query + extra)).json()
                scope = {"result": search["result"], "town": "3166848"}
                assert (await client.get(f"/api/details/{search['result']}/3166848")).is_success
                assert (await client.post(base + "/preview", json=scope)).is_success
                previous = len(calls)
                opened = (await client.post(base + "/open", json=scope)).json()
                if extra:
                    assert not opened["automatic"]
                    assert calls == []
                elif not previous:
                    assert opened["automatic"]
                    for _ in range(100):
                        if (await client.get(base + "/status")).json()["state"] == "complete":
                            break
                        await asyncio.sleep(0.01)
                    assert len(calls) == 1
                else:
                    assert opened["missing"] == 0
            assert len(calls) == 1
            assert calls[0].url.params["end_date"] == "2025-01-31"
            assert (await client.post(base + "/open", json={"result": scope["result"]})).is_error

    asyncio.run(verify())


def test_posted_search_preserves_repeated_values_and_origin(study) -> None:
    async def verify() -> None:
        app = build_app(study)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=study.origin) as client:
            filters = {"month": [1, 12], "country": ["IT"], "exclude": ["FR", "ES"], "rules": " " * 24000 + "[]"}
            assert (await client.post("/api/results", json=filters)).status_code == HTTPStatus.FORBIDDEN
            response = await client.post("/api/results", headers={"Origin": study.origin}, json=filters)
            assert response.status_code == HTTPStatus.OK
            assert len(response.json()["calendar"]["groups"]) == len(filters["month"])
            assert response.json()["excluded"] == ["ES", "FR"]
            assert response.json()["total"] == len(["Seborga", "Sanremo"])

    asyncio.run(verify())


def test_misspelled_controls_never_run_a_default_search(study) -> None:
    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin, headers={"origin": study.origin}
        ) as client:
            key = (await client.get("/api/results")).json()["result"]
            for url in (
                "/api/preview?months=1",
                "/api/results?countries=IT",
                f"/api/map/{key}?layers=town&bounds=42&bounds=7&bounds=44&bounds=8",
            ):
                assert (await client.get(url)).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            for body in (
                {"countries": ["IT"]},
                {"measure": '{"keys":"sunshine_hours"}'},
                {"stat": '{"methods":"median"}'},
                {"rules": '[{"important":"high"}]'},
            ):
                response = await client.post("/api/results", json=body)
                assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
                assert "detail" in response.json()
            assert (await client.get(f"/api/details/{key}/3167777")).is_success

    asyncio.run(verify())


def test_workspace_read_failures_are_safe_conflicts(study) -> None:
    db = Workspace(study.workspace)
    study.workspace.mkdir()
    db.file.write_bytes(b"not a database")

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            for path in ("/api/defaults", "/api/results", "/api/personal"):
                response = await client.get(path)
                assert response.status_code == HTTPStatus.CONFLICT
                assert "workspace" in response.json()["detail"].lower()
                assert str(db.file) not in response.text

    asyncio.run(verify())


def test_catalogue_provenance_changes_expire_results(study) -> None:
    root = study.cache / "discovery-europe-no-fr-es-december"
    scope = root / "scope.json"

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            original = (await client.get("/api/results")).json()
            scope.write_text(json.dumps({"cities_sha256": "new"}))
            assert (await client.get(f"/api/details/{original['result']}/3167777")).status_code == HTTPStatus.CONFLICT
            updated = (await client.get("/api/results")).json()
            assert updated["catalogue"]["cities"] == "new"
            assert updated["catalogue"]["date"] == "unspecified"
            scope.write_text(json.dumps({"model": "era5"}))
            assert (await client.get("/api/results")).status_code == HTTPStatus.CONFLICT

    asyncio.run(verify())


def test_nonfinite_independent_evidence_cannot_extend_checked_dates(study) -> None:
    cache = ParquetCache(study.cache, study.dataset + "-town-verification")
    source = "https://meteo.tuks.cz/v1/archive"
    town = Location("3167777", "Sanremo", 43.81725, 7.7772)
    cell = IfsCell(656, 57)
    rows: dict[date, dict[str, float | None]] = {date(2025, 12, day): dict.fromkeys(UNITS, 0.0) for day in (1, 2, 3)}
    rows[date(2025, 12, 2)]["precipitation_sum"] = float("nan")
    with cache.lock_import():
        cache.bind_towns(source, model=IFS_MODEL, archive_revision="tuks-ifs-observed-2026-12-17")
        cache.save(town, source, ArchiveResult(cell.centre, [], dict(UNITS), rows, [], [], len(rows)))

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            key = (await client.get("/api/results")).json()["result"]
            detail = (await client.get(f"/api/details/{key}/3167777")).json()
            assert detail["check"]["dates"] == [["2025-12-01", "2025-12-01"], ["2025-12-03", "2025-12-03"]]

    asyncio.run(verify())


def test_invalid_cell_catalogue_does_not_disclose_local_paths(study) -> None:
    cells = study.cache / "discovery-europe-no-fr-es-december" / "cells.csv"
    cells.write_text("invalid")

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(study)), base_url=study.origin
        ) as client:
            response = await client.get("/api/results")
            assert response.status_code == HTTPStatus.CONFLICT
            assert str(study.cache) not in response.text
            assert "catalogue" in response.json()["detail"].lower()

    asyncio.run(verify())
