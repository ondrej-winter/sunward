import traceback
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from sunward.bootstrap import hosted
from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter import EnvSettingsAdapter
from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter.settings import EnvSettings
from sunward.features.runtime_configuration.application.dtos import AppSettings
from sunward.features.runtime_configuration.application.exceptions import ConfigurationError
from tests.unit.test_pilot_failures import run_cli

DOTENV = Path(".env")
ADAPTER = EnvSettingsAdapter()


def test_defaults_and_command_scopes(monkeypatch) -> None:
    monkeypatch.setenv("UNRELATED", "ignored")
    DOTENV.write_text("OPEN_METEO_BASE_URL=invalid\nSUNWARD_HOST=\nSUNWARD_ASSETS_DIR=\n")
    settings = ADAPTER.load("diagnostics_enabled")
    assert type(settings) is AppSettings
    assert settings == AppSettings()
    with pytest.raises(ConfigurationError, match="SUNWARD_ASSETS_DIR"):
        ADAPTER.load("assets")
    DOTENV.write_text("SUNWARD_DIAGNOSTICS=1\n")
    assert ADAPTER.load("assets", "diagnostics_enabled").diagnostics_enabled


@pytest.mark.parametrize(
    ("field", "key"), [("hosted_hostname", "SUNWARD_HOST"), ("open_meteo_base_url", "OPEN_METEO_BASE_URL")]
)
def test_missing_required_setting_is_safe(field, key) -> None:
    DOTENV.write_text("UNRELATED_SECRET=private-value\n")
    with pytest.raises(ConfigurationError, match=key) as error:
        ADAPTER.load(field)
    rendered = "".join(traceback.format_exception(error.value))
    assert "private-value" not in rendered
    assert "ValidationError" not in rendered


@pytest.mark.parametrize("key", ["Sunward_Assets_Dir", "Assets"])
@pytest.mark.parametrize("file_key", ["SUNWARD_ASSETS_DIR", "assets"])
def test_source_precedence_and_no_blank_fallback(monkeypatch, key, file_key) -> None:
    DOTENV.write_text(f"{file_key}=from-file\n")
    assert ADAPTER.load("assets").assets == Path("from-file")
    monkeypatch.setenv(key, "  ~/from-process  ")
    snapshot = ADAPTER.load("assets")
    monkeypatch.setenv(key, "  ")
    with pytest.raises(ConfigurationError, match="SUNWARD_ASSETS_DIR"):
        ADAPTER.load("assets")
    assert snapshot.assets == Path("~/from-process")


@pytest.mark.parametrize("process", [True, False])
def test_preferred_spelling_wins_within_source(monkeypatch, process) -> None:
    values = {
        "SUNWARD_HOST": "  public.example  ",
        "hosted_hostname": "other.example",
        "SUNWARD_DIAGNOSTICS": " 1 ",
        "diagnostics_enabled": "0",
    }
    if process:
        for name, value in values.items():
            monkeypatch.setenv(name, value)
    else:
        DOTENV.write_text("".join(f'{name}="{value}"\n' for name, value in values.items()))
    settings = ADAPTER.load("hosted_hostname", "diagnostics_enabled")
    assert settings.hosted_hostname == "public.example"
    assert settings.diagnostics_enabled


@pytest.mark.parametrize("host", ["", "  ", "Upper.example", "sunward.example:443", "https://sunward.example"])
def test_bad_host_does_not_start_server(monkeypatch, host) -> None:
    monkeypatch.setenv("SUNWARD_HOST", host)
    with patch.object(hosted, "hosted_app") as build, pytest.raises(SystemExit, match="SUNWARD_HOST"):
        hosted.main()
    build.assert_not_called()


def test_hosted_startup_uses_snapshot() -> None:
    DOTENV.write_text("SUNWARD_HOST=private.example\nSUNWARD_DIAGNOSTICS=1\n")
    with patch.object(hosted, "hosted_app") as build, patch.object(hosted.uvicorn, "run") as run:
        hosted.main()
    build.assert_called_once()
    settings = build.call_args.args[0]
    assert settings.hosted_hostname == "private.example"
    assert settings.diagnostics_enabled
    assert settings.cache == Path("/data/cache")
    assert run.call_args.args == (build.return_value,)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "https://private-value@host",
        "http://host:private-value",
        "https://host?key=private-value",
        "http://host/#private-value",
        "http://host/private-value/..",
        "http://host:",
        "https://private-value%40host",
    ],
)
def test_invalid_archive_is_sanitized(monkeypatch, value) -> None:
    DOTENV.write_text("OPEN_METEO_BASE_URL=https://file.example\n")
    monkeypatch.setenv("Open_Meteo_Base_Url", value)
    with pytest.raises(ConfigurationError, match="OPEN_METEO_BASE_URL") as error:
        ADAPTER.load("open_meteo_base_url")
    rendered = "".join(traceback.format_exception(error.value))
    assert "private-value" not in rendered
    assert "ValidationError" not in rendered


def test_private_values_stay_out_of_representations() -> None:
    DOTENV.write_text(
        'OPEN_METEO_BASE_URL="  https://private.example:8000/  "\n'
        "SUNWARD_HOST=private.example\nSUNWARD_ASSETS_DIR=private\n"
    )
    assert ADAPTER.load("open_meteo_base_url").open_meteo_base_url == "https://private.example:8000/"
    settings = ADAPTER.load("open_meteo_base_url", "hosted_hostname", "assets")
    assert "private" not in repr(settings)
    assert "private" not in repr(EnvSettings())


def test_dotenv_failures_are_safe_even_with_required_environment(monkeypatch) -> None:
    monkeypatch.setenv("OPEN_METEO_BASE_URL", "http://localhost:8080")
    DOTENV.write_bytes(b"SECRET=\xff\n")
    with pytest.raises(ConfigurationError, match="UTF-8") as error:
        ADAPTER.load("open_meteo_base_url")
    assert "UnicodeDecodeError" not in "".join(traceback.format_exception(error.value))
    with (
        patch("builtins.open", side_effect=PermissionError("private-value")),
        pytest.raises(ConfigurationError, match="permissions") as error,
    ):
        ADAPTER.load("open_meteo_base_url")
    assert "private-value" not in "".join(traceback.format_exception(error.value))


def test_geonames_is_a_cli_only_input(monkeypatch) -> None:
    launch = Mock(return_value=0)
    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    DOTENV.write_text(
        "SUNWARD_GEONAMES=towns\nSUNWARD_CACHE_DIR=weather\nSUNWARD_DIAGNOSTICS=1\nOPEN_METEO_BASE_URL=invalid\n"
    )
    assert run_cli(monkeypatch, "explore") == 0
    settings = launch.call_args.args[0]
    assert settings.geonames_dir == Path("weather/catalogue-europe")
    assert launch.call_args.kwargs["geonames"] is None
    assert settings.diagnostics_enabled
    monkeypatch.setenv("SUNWARD_GEONAMES", "obsolete")
    assert run_cli(monkeypatch, "explore", "--geonames", "explicit") == 0
    assert launch.call_args.kwargs["geonames"] == Path("explicit")
    assert launch.call_args.args[0] == settings


@pytest.mark.parametrize("command", [("explore",), ("catalogue", "build")])
def test_blank_geonames_is_rejected(monkeypatch, capsys, command) -> None:
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, *command, "--geonames", " ")
    assert "--geonames" in capsys.readouterr().err


def test_explorer_paths_and_port_follow_flag_process_file_precedence(monkeypatch) -> None:
    DOTENV.write_text("SUNWARD_CACHE_DIR=weather\nSUNWARD_ASSETS_DIR=dist\nSUNWARD_PORT=9001\n")
    launch = Mock(return_value=0)
    monkeypatch.setattr("sunward.bootstrap.explorer.launch", launch)
    monkeypatch.setenv("SUNWARD_ASSETS_DIR", "process")
    assert run_cli(monkeypatch, "explore") == 0
    settings = launch.call_args.args[0]
    assert (settings.cache, settings.assets, settings.port) == (
        Path("weather"),
        Path("process"),
        9001,
    )
    monkeypatch.setenv("SUNWARD_PORT", "invalid")
    assert run_cli(monkeypatch, "explore", "--assets", "web", "--port", "8000") == 0
    settings = launch.call_args.args[0]
    assert (settings.assets, settings.port) == (Path("web"), 8000)


@pytest.mark.parametrize(
    ("flag", "key"),
    [
        ("--assets", "SUNWARD_ASSETS_DIR"),
        ("--cache-dir", "SUNWARD_CACHE_DIR"),
    ],
)
def test_blank_path_cannot_select_current_directory(monkeypatch, capsys, flag, key) -> None:
    with patch("sunward.bootstrap.explorer.launch") as launch:
        for value, arguments in [("fallback", ("explore", flag, "")), (" ", ("explore",))]:
            monkeypatch.setenv(key, value)
            with pytest.raises(SystemExit):
                run_cli(monkeypatch, *arguments)
            assert key in capsys.readouterr().err
        launch.assert_not_called()


@pytest.mark.parametrize("file_key", ["SUNWARD_CACHE_DIR", "cache"])
@pytest.mark.parametrize("process_key", ["SUNWARD_CACHE_DIR", "CaChe"])
def test_cache_precedence_across_spellings(monkeypatch, file_key, process_key) -> None:
    DOTENV.write_text(f"{file_key}=file-value\n")
    monkeypatch.setenv(process_key, "  from process  ")
    assert ADAPTER.load("cache").cache == Path("from process")
    monkeypatch.setenv(process_key, " ")
    with pytest.raises(ConfigurationError, match="SUNWARD_CACHE_DIR"):
        ADAPTER.load("cache")
    assert ADAPTER.load("cache", cache="explicit").cache == Path("explicit")


def test_unscoped_adapter_loads_all_configured_values_with_dto_defaults() -> None:
    DOTENV.write_text("SUNWARD_CACHE_DIR=weather\nassets=web\nSUNWARD_PORT=8877\n")
    assert ADAPTER.load() == AppSettings(cache=Path("weather"), assets=Path("web"), port=8877)


def test_scoped_adapter_ignores_unrelated_field_name_aliases(monkeypatch) -> None:
    monkeypatch.setenv("CACHE", " ")
    monkeypatch.setenv("PORT", "invalid")
    monkeypatch.setenv("SUNWARD_DIAGNOSTICS", "1")
    assert ADAPTER.load("diagnostics_enabled") == AppSettings(diagnostics_enabled=True)
