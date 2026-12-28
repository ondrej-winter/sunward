"""Application defaults must work without environment access."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from sunward.features.runtime_configuration.application.dtos import AppSettings


def test_local_defaults_ignore_environment(monkeypatch) -> None:
    monkeypatch.setenv("SUNWARD_CACHE_DIR", "private")
    Path(".env").write_bytes(b"invalid=\xff")
    settings = AppSettings()
    assert settings.cache == Path(".sunward-cache")
    assert settings.assets == Path("web/dist")
    assert settings.origin == "http://127.0.0.1:8765"
    assert settings.open_meteo_base_url is settings.hosted_hostname is None
    assert settings.geonames_dir == Path(".sunward-cache/catalogue-europe")
    assert not settings.diagnostics_enabled
    with pytest.raises(FrozenInstanceError):
        settings.cache = Path("elsewhere")  # ty: ignore[invalid-assignment]


def test_hosted_defaults_keep_persistent_paths() -> None:
    settings = AppSettings.hosted()
    assert settings.cache == Path("/data/cache")
    assert settings.geonames_dir == Path("/data/cache/catalogue-europe")
    assert not hasattr(settings, "dataset")
    assert not hasattr(settings, "vintage")
