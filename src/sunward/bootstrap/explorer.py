"""Compose the single-process Sunward explorer."""

from __future__ import annotations

import asyncio
import webbrowser
from contextlib import suppress
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn

from sunward.adapters.inbound.web.access import BrowserAccess
from sunward.adapters.inbound.web.app import application
from sunward.adapters.inbound.web.downloads import downloads_api
from sunward.adapters.inbound.web.results import results_api
from sunward.diagnostics import current
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.geonames import IFS_CUTOFF_KM
from sunward.features.climate.domain import SANREMO, Location, Period, parse_date
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.catalogue import DECEMBER_CUTOFF_KM, EUROPE
from sunward.features.explorer.adapters.downloads import Downloads
from sunward.features.explorer.adapters.gaps import Scope, preview
from sunward.features.explorer.adapters.jobs import Jobs
from sunward.features.explorer.adapters.study import DecemberStudy
from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.application import Searches
from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS

if TYPE_CHECKING:
    from socket import socket

    from fastapi import FastAPI

HOST = "127.0.0.1"


@dataclass(frozen=True)
class Settings:
    """Paths and address supplied by the local operator."""

    assets: Path = Path("web/dist")
    cache: Path = Path(".sunward-cache")
    dataset: str = "ifs-europe-no-fr-es-december"
    port: int = 8765
    geonames: Path | None = None
    workspace: Path = Path.home() / "Library/Application Support/Sunward"
    vintage: str = "unspecified"
    december_study: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:  # noqa: PLR2004 - a fixed TCP port is required for origin checks
            msg = "Choose a --port from 1 through 65535."
            raise ValueError(msg)
        if self.vintage != "unspecified":
            parse_date(self.vintage)

    @property
    def origin(self) -> str:
        """Return the sole accepted browser origin."""
        return f"http://{HOST}" if self.port == 80 else f"http://{HOST}:{self.port}"  # noqa: PLR2004


def build_app(settings: Settings, *, access: BrowserAccess | None = None) -> FastAPI:
    """Connect the persistent cache to the HTTP adapter."""
    cache = ParquetCache(settings.cache, settings.dataset)

    def coverage() -> bool:
        cell = IfsCell.nearest(SANREMO.latitude, SANREMO.longitude)
        location = Location(cell.cell_id, SANREMO.name, *cell.centre)
        try:
            return not preview(
                cache, Scope(cache.dataset, (location.location_id,), (Period(date(2025, 12, 1), date(2025, 12, 31)),))
            ).missing
        except (ValueError, OSError):
            if event := current():
                event.cause = "coverage_check"
            return False

    root = settings.cache / EUROPE
    if settings.december_study or not root.exists():
        root = settings.cache / "discovery-europe-no-fr-es-december"
    cutoff = DECEMBER_CUTOFF_KM if settings.december_study else IFS_CUTOFF_KM
    study = DecemberStudy(cache, root, settings.geonames, settings.vintage, cutoff=cutoff)
    full = settings.geonames is not None or root.name == EUROPE
    exclusions = () if full and not settings.december_study else DEFAULT_EXCLUSIONS
    searches = Searches(study)
    api = results_api(searches, Workspace(settings.workspace, exclusions))
    jobs = Jobs(cache, searches.publication)
    api.include_router(downloads_api(Downloads(study, searches), jobs))
    return application(settings.assets, access or BrowserAccess(settings.origin), coverage, api, jobs.close)


def launch(settings: Settings, *, browser: bool) -> int:
    """Open the browser only after the loopback socket is listening."""

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets: list[socket] | None = None) -> None:
            await super().startup(sockets)
            if self.started and browser:
                await asyncio.to_thread(webbrowser.open, settings.origin)

    config = uvicorn.Config(build_app(settings), host=HOST, port=settings.port, proxy_headers=False, access_log=False)
    with suppress(KeyboardInterrupt):
        LocalServer(config).run()
    return 0
