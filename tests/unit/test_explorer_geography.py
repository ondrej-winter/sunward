import asyncio
from http import HTTPStatus
from zipfile import ZipFile

import httpx
import pytest

from sunward.bootstrap.explorer import Settings, build_app
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.geonames import matches
from sunward.features.climate.domain import IFS_MODEL


@pytest.fixture
def local(tmp_path) -> Settings:
    (tmp_path / "index.html").write_text("Sunward")
    (tmp_path / "countryInfo.txt").write_text("".join(c + "\t" * 8 + "EU\n" for c in ("FR", "ES", "IT", "RU")))
    points = [
        ("1", "Shared", "IT", 43.81725, 7.7772),
        ("2", "Shared", "FR", 43.81725, 7.7772),
        ("3", "Island", "FR", 42, 9),
        ("4", "Island", "ES", 28, -16),
        ("5", "Remote", "RU", 70, 80),
        ("6", "Genoa", "IT", 44.4056, 8.9463),
    ]
    with ZipFile(tmp_path / "cities500.zip", "w") as archive:
        archive.writestr(
            "cities500.txt",
            "".join(f"{key}\t{name}\t\t\t{lat}\t{lon}\tP\tPPL\t{country}\n" for key, name, country, lat, lon in points),
        )
    settings = Settings(assets=tmp_path, cache=tmp_path, geonames=tmp_path, workspace=tmp_path / "personal")
    cache = ParquetCache(tmp_path, settings.dataset)
    with cache.lock_import():
        cache.bind_grid("https://meteo.tuks.cz/v1/archive", "tuks-ifs-observed-2026-12-17", model=IFS_MODEL)
    return settings


def test_geography_filters_before_cells(local) -> None:
    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(local)), base_url=local.origin
        ) as client:
            default = (await client.get("/api/results")).json()
            assert (default["total"], default["cells"]) == (2, 2)
            assert default["excluded"] == ["ES", "FR"]
            assert default["unmatched"] == {"outside_archive": 1}
            cutoff = 25
            assert default["catalogue"]["cutoff"] == cutoff
            assert default["catalogue"]["grid"] == "ecmwf_ifs:o1280"
            both = (await client.get("/api/results?exclude=&name=shared")).json()
            assert [(t["id"], t["country"]) for t in both["rows"]] == [("1", "IT"), ("2", "FR")]
            all_cells = 4
            assert both["cells"] == all_cells
            region = (await client.get("/api/results?exclude=&country=ES&country=IT")).json()
            assert {t["id"] for t in region["rows"]} == {"1", "4", "6"}
            bounds = (await client.get("/api/results?bounds=43&bounds=7&bounds=44&bounds=8")).json()
            assert [r["id"] for r in bounds["rows"]] == ["1"]
            assert (await client.get("/api/results?bounds=43")).is_error
            assert (await client.get("/api/results?country=ZZ")).is_error
            assert (await client.get("/api/results")).json()["excluded"] == ["ES", "FR"]

    asyncio.run(verify())


def test_defaults_survive_relaunch(local) -> None:
    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(local)), base_url=local.origin, headers={"origin": local.origin}
        ) as client:
            assert (await client.put("/api/defaults", json={"excluded": ["ES"]})).is_success
            assert (await client.put("/api/defaults", json={"excluded": ["xx"]})).is_error
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(local)), base_url=local.origin
        ) as client:
            assert (await client.get("/api/defaults")).json()["excluded"] == ["ES"]
            assert (await client.get("/api/results?exclude=FR")).json()["excluded"] == ["FR"]
            assert (await client.get("/api/results")).json()["excluded"] == ["ES"]

    asyncio.run(verify())


def test_unmatched_and_invalid_defaults(local) -> None:
    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(local)), base_url=local.origin, headers={"origin": local.origin}
        ) as client:
            response = await client.get("/api/places?name=Remote")
            assert response.is_success
            assert response.json()[0]["status"] == "outside_archive"
            assert (await client.put("/api/defaults", json={"excluded": ["ZZ"]})).is_error
            assert (await client.get("/api/defaults")).json()["excluded"] == ["ES", "FR"]

    asyncio.run(verify())


def test_cutoff_and_centre_bounds(local) -> None:
    assert local.geonames
    archive = local.geonames / "cities500.zip"
    first = next(matches(archive, {"IT"}, 25, IFS_MODEL))
    assert first.distance is not None
    assert next(matches(archive, {"IT"}, first.distance, IFS_MODEL)).status == "matched"
    assert next(matches(archive, {"IT"}, first.distance / 2, IFS_MODEL)).status == "over_distance_cutoff"
    with ZipFile(archive, "w") as data:
        data.writestr("cities500.txt", "7\tLimit\t\t\t81.99999\t59.99999\tP\tPPL\tRU\n")
    assert next(matches(archive, {"RU"}, 25, IFS_MODEL)).status == "cell_outside_archive"


@pytest.mark.parametrize("bad", ["zip", "countries", "missing", "town", "duplicate", "coordinate"])
def test_unusable_catalogue_is_a_recoverable_conflict(local, bad) -> None:
    assert local.geonames
    archive = local.geonames / "cities500.zip"
    if bad == "zip":
        archive.write_bytes(b"truncated")
    elif bad == "countries":
        (local.geonames / "countryInfo.txt").write_text("IT\n")
    else:
        row = "1\tTown\t\t\t42\t9\tP\tPPL\tIT\n"
        with ZipFile(archive, "w") as data:
            if bad != "missing":
                data.writestr(
                    "cities500.txt",
                    {"town": "1\tTown", "duplicate": row * 2, "coordinate": row.replace("42", "nan")}[bad],
                )

    async def verify() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app(local)), base_url=local.origin
        ) as client:
            response = await client.get("/api/results")
            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["detail"]

    asyncio.run(verify())
