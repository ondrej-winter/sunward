"""Keep CLI and server tests independent of the operator's settings and cache."""

import os

import pytest

from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter.settings import ALIASES


@pytest.fixture(autouse=True)
def isolate_runtime(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    keys = {*ALIASES, *(name.casefold() for name in ALIASES.values())}
    for name in tuple(os.environ):
        if name.casefold() in keys:
            monkeypatch.delenv(name)
