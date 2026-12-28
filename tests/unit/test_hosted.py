import asyncio
from http import HTTPStatus
from io import BytesIO
from stat import S_IMODE
from unittest.mock import patch
from zipfile import ZipFile
lazy from pathlib import Path

import httpx
import pytest

from sunward.adapters.inbound.web.access import BrowserAccess
from sunward.bootstrap.hosted import hosted_app, hosted_settings
from tests.unit.test_archive_cli import mock_http
from tests.unit.test_explorer_jobs import response

PRIVATE_FILE = 0o600
HOST = "sunward.example.com"
ORIGIN = f"https://{HOST}"


@pytest.mark.parametrize("host", ["", "http://example.org", "localhost:8765", "user@example.org", "example.org/path"])
def test_invalid_public_host_fails_before_catalogue(tmp_path, monkeypatch, host) -> None:
    monkeypatch.setenv("SUNWARD_HOST", host)
    with pytest.raises(ValueError, match="SUNWARD_HOST"):
        hosted_app(hosted_settings(), tmp_path)
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize("password", [None, "", "short", " " * 40])
def test_hosted_access_requires_password(password) -> None:
    with pytest.raises(ValueError, match="password"):
        BrowserAccess(ORIGIN, password)


@pytest.fixture
def server(tmp_path, monkeypatch) -> tuple[Path, list[str]]:
    monkeypatch.chdir(tmp_path)
    assets = tmp_path / "web/dist"
    assets.mkdir(parents=True)
    (assets / "index.html").write_text("Sunward")
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr(
            "allCountries.txt",
            "3167777\tSanremo\t\t\t43.81725\t7.7772\tP\tPPL\tIT\t\t08\tIM\t008055\t04\t47043\t15\t22\tEurope/Rome\t2025-01-01\n",
        )
    calls = []

    def serve(request):
        calls.append(request.url.host)
        if request.url.host == "download.geonames.org":
            if request.url.path.endswith("allCountries.zip"):
                return httpx.Response(200, content=stream.getvalue())
            return httpx.Response(200, text="IT" + "\t" * 8 + "EU\n")
        assert request.url.copy_with(query=None) == httpx.URL("http://ifs-archive:8080/v1/archive")
        return httpx.Response(200, json=response(request))

    mock_http(monkeypatch, httpx.MockTransport(serve))
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("SUNWARD_HOST", HOST)
    monkeypatch.setenv("SUNWARD_CACHE_DIR", str(data / "weather"))
    return data, calls


def test_hosted_access_protects_static_api_and_writes(server) -> None:
    data, calls = server
    app = hosted_app(hosted_settings(), data)
    password = (data / "password").read_text().strip()
    assert S_IMODE((data / "password").stat().st_mode) == PRIVATE_FILE
    assert password not in repr(BrowserAccess(ORIGIN, password))

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            for path in ("/", "/api/results", "/api/downloads/status"):
                denied = await client.get(path)
                assert denied.status_code == HTTPStatus.UNAUTHORIZED
                assert denied.headers["www-authenticate"].startswith("Basic ")
            client.auth = ("sunward", "wrong")
            assert (await client.get("/")).status_code == HTTPStatus.UNAUTHORIZED
            client.auth = ("sunward", password)
            assert (await client.get("/")).text == "Sunward"
            spoofed = {"host": "other.example", "x-forwarded-host": HOST}
            assert (await client.get("/", headers=spoofed)).status_code == HTTPStatus.FORBIDDEN
            for headers in ({}, {"origin": f"http://{HOST}"}, {"origin": "https://other.example"}):
                result = await client.post("/api/downloads/resume", headers=headers)
                assert result.status_code == HTTPStatus.FORBIDDEN

    asyncio.run(verify())
    assert calls == ["download.geonames.org"] * 2


def test_hosted_restart_reuses_catalogue_and_weather(server) -> None:
    data, calls = server

    async def verify() -> None:
        app = hosted_app(hosted_settings(), data)
        auth = ("sunward", (data / "password").read_text().strip())
        options = {"origin": ORIGIN}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, auth=auth, headers=options
        ) as client:
            search = await client.get("/api/results?month=12&first=2025&last=2025")
            assert search.raise_for_status().json()["catalogue"]["dataset"] == "ifs-europe"
            action = {"result": search.json()["result"], "town": "3167777"}
            assert (await client.post("/api/downloads/open", json=action)).json()["automatic"]
            for _ in range(200):
                if (await client.get("/api/downloads/status")).json()["state"] == "complete":
                    break
                await asyncio.sleep(0.01)
            assert (await client.get("/api/downloads/status")).json()["state"] == "complete"
        restarted = hosted_app(hosted_settings(), data)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=restarted), base_url=ORIGIN, auth=auth
        ) as client:
            assert (await client.get("/api/status")).json() == {"sanremo": True}
            assert (await client.get("/api/downloads/status")).json()["state"] == "complete"

    asyncio.run(verify())
    assert calls == ["download.geonames.org", "download.geonames.org", "ifs-archive"]
    assert not list(data.rglob("*.sqlite3"))
    assert (data / "weather/catalogue-europe/scope.json").is_file()


def test_hosted_rejects_storage_outside_volume_before_creating_password(tmp_path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("SUNWARD_HOST", HOST)
    monkeypatch.setenv("SUNWARD_CACHE_DIR", str(data / "../unmounted"))
    with pytest.raises(ValueError, match="SUNWARD_CACHE_DIR"), patch("sunward.bootstrap.hosted.build"):
        hosted_app(hosted_settings(), data)
    assert not list(data.iterdir())
