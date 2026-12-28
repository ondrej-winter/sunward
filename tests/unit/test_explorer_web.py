import asyncio
from http import HTTPStatus

import httpx
import pytest

from sunward.bootstrap.explorer import build_app
from sunward.features.runtime_configuration.application.dtos import AppSettings
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli

ORIGIN = "http://127.0.0.1:8765"


def test_explore_launch(tmp_path, monkeypatch, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "explore", "--assets", str(tmp_path), "--cache-dir", str(tmp_path))
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "npm run build" in capsys.readouterr().err


def test_local_only(tmp_path) -> None:
    (tmp_path / "index.html").write_text("Sunward")
    app = build_app(AppSettings(assets=tmp_path, cache=tmp_path))

    async def check() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            assert (await client.get("/")).text == "Sunward"
            assert (await client.get("/api/status")).json()["sanremo"] is False
            assert (await client.get("/", headers={"host": "foo.example"})).status_code == HTTPStatus.FORBIDDEN
            for headers in [{}, {"origin": "https://foo.example"}]:
                assert (await client.post("/api/status", headers=headers)).status_code == HTTPStatus.FORBIDDEN
            assert (
                await client.post("/api/status", headers={"origin": ORIGIN})
            ).status_code == HTTPStatus.METHOD_NOT_ALLOWED

    asyncio.run(check())


def test_cli_interrupt_after_start(monkeypatch, tmp_path) -> None:
    (tmp_path / "index.html").write_text("Sunward")
    opened = []

    async def start(server, sockets=None) -> None:
        assert sockets is None
        server.started = True

    def stop(server) -> None:
        asyncio.run(server.startup())
        raise KeyboardInterrupt

    monkeypatch.setattr("uvicorn.Server.startup", start)
    monkeypatch.setattr("uvicorn.Server.run", stop)
    monkeypatch.setattr("webbrowser.open", opened.append)
    for flags in [(), ("--no-browser",)]:
        assert run_cli(monkeypatch, "explore", "--assets", str(tmp_path), "--cache-dir", str(tmp_path), *flags) == 0
    assert opened == [ORIGIN]


@pytest.mark.parametrize(("flag", "value"), [("--port", "0"), ("--port", "65536"), ("--catalogue-date", "2025-02-29")])
def test_bad_launch_settings_fail_before_setup(monkeypatch, tmp_path, capsys, flag, value) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "explore", "--assets", str(tmp_path), flag, value)
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    assert "npm run build" not in capsys.readouterr().err


def test_default_http_port_uses_browser_origin() -> None:
    assert AppSettings(port=80).origin == "http://127.0.0.1"
