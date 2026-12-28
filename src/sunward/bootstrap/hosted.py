"""Run one private Sunward instance behind a TLS-terminating reverse proxy."""

from __future__ import annotations

import os
import sys
from secrets import token_urlsafe
from typing import TYPE_CHECKING

import uvicorn

from sunward.adapters.inbound.web.access import BrowserAccess
from sunward.bootstrap.explorer import build_app
from sunward.features.explorer.adapters.europe import build
from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter import EnvSettingsAdapter
from sunward.features.runtime_configuration.application.dtos import AppSettings
from sunward.features.runtime_configuration.application.dtos.app_settings import DATA_ROOT
from sunward.features.runtime_configuration.application.exceptions import ConfigurationError

if TYPE_CHECKING:
    from pathlib import Path

    from fastapi import FastAPI


def _password(file: Path) -> str:
    if not file.exists():
        with open(file, "x", encoding="ascii", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(token_urlsafe(32) + "\n")
    return file.read_text(encoding="ascii").strip()


def hosted_settings() -> AppSettings:
    """Load one snapshot with persistent defaults."""
    return EnvSettingsAdapter().load("hosted_hostname", "cache", "diagnostics_enabled", defaults=AppSettings.hosted())


def hosted_app(settings: AppSettings, data: Path = DATA_ROOT) -> FastAPI:
    """Initialise a persistent catalogue once and check it on subsequent starts."""
    if not settings.hosted_hostname:
        msg = "Set SUNWARD_HOST to the public DNS name."
        raise ConfigurationError(msg)
    if not settings.cache.is_absolute() or data.resolve() not in settings.cache.resolve().parents:
        msg = "Set SUNWARD_CACHE_DIR to a directory inside the persistent /data volume."
        raise ConfigurationError(msg)
    access = BrowserAccess(f"https://{settings.hosted_hostname}", _password(data / "password"))
    sys.stderr.write("Preparing the European town catalogue…\n")
    build(settings.geonames_dir)
    return build_app(settings, access=access, archive_endpoint="http://ifs-archive:8080/v1/archive")


def main() -> None:
    """Validate hosted settings before creating persistent state."""
    try:
        settings = hosted_settings()
        app = hosted_app(settings)
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104 - internal container network only
        port=settings.port,
        proxy_headers=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
