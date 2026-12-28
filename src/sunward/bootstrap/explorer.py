"""Compose the single-process Sunward explorer."""

from __future__ import annotations

import asyncio
import webbrowser
from contextlib import suppress
from datetime import date
from typing import TYPE_CHECKING, TypedDict, Unpack

import uvicorn

from sunward.adapters.inbound.web.access import BrowserAccess
from sunward.adapters.inbound.web.app import application
from sunward.adapters.inbound.web.downloads import downloads_api
from sunward.adapters.inbound.web.results import results_api
from sunward.diagnostics import current
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.geonames import IFS_CUTOFF_KM
from sunward.features.climate.domain import SANREMO, Location, Period
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.catalogue import DECEMBER_CUTOFF_KM
from sunward.features.explorer.adapters.downloads import Downloads
from sunward.features.explorer.adapters.europe import DATASET
from sunward.features.explorer.adapters.gaps import Scope, preview
from sunward.features.explorer.adapters.jobs import Jobs
from sunward.features.explorer.adapters.study import DecemberStudy
from sunward.features.explorer.application import Searches
from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS
from sunward.features.explorer.domain.downloads import ENDPOINT
from sunward.features.runtime_configuration.application.dtos.app_settings import LOOPBACK

if TYPE_CHECKING:
    from pathlib import Path
    from socket import socket

    from fastapi import FastAPI

    from sunward.features.runtime_configuration.application.dtos import AppSettings


DECEMBER_DATASET = "ifs-europe-no-fr-es-december"


class ExplorerOptions(TypedDict, total=False):
    """Per-command overrides for local exploration and historical replay."""

    dataset: str | None
    december_study: bool
    geonames: Path | None
    catalogue_date: date | None


def build_app(
    settings: AppSettings,
    *,
    access: BrowserAccess | None = None,
    archive_endpoint: str = ENDPOINT,
    **options: Unpack[ExplorerOptions],
) -> FastAPI:
    """Connect the persistent cache to the HTTP adapter."""
    december_study = options.get("december_study", False)
    geonames = options.get("geonames")
    dataset = options.get("dataset")
    built = not december_study and settings.geonames_dir.exists()
    root = settings.geonames_dir if built else settings.cache / "discovery-europe-no-fr-es-december"
    if dataset is None:
        dataset = DATASET if built else DECEMBER_DATASET
    cache = ParquetCache(settings.cache, dataset)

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

    cutoff = DECEMBER_CUTOFF_KM if december_study else IFS_CUTOFF_KM
    study = DecemberStudy(cache, root, geonames, catalogue_date=options.get("catalogue_date"), cutoff=cutoff)
    full = geonames is not None or built
    exclusions = () if full and not december_study else DEFAULT_EXCLUSIONS
    searches = Searches(study)
    api = results_api(searches, exclusions)
    jobs = Jobs(
        cache,
        searches.publication,
        diagnostics_enabled=settings.diagnostics_enabled,
        archive_endpoint=archive_endpoint,
    )
    api.include_router(downloads_api(Downloads(study, searches), jobs))
    return application(
        settings.assets,
        access or BrowserAccess(settings.origin),
        coverage,
        api,
        jobs.close,
        diagnostics_enabled=settings.diagnostics_enabled,
    )


def launch(
    settings: AppSettings,
    *,
    browser: bool,
    **options: Unpack[ExplorerOptions],
) -> int:
    """Open the browser only after the loopback socket is listening."""

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets: list[socket] | None = None) -> None:
            await super().startup(sockets)
            if self.started and browser:
                await asyncio.to_thread(webbrowser.open, settings.origin)

    config = uvicorn.Config(
        build_app(settings, **options),
        host=LOOPBACK,
        port=settings.port,
        proxy_headers=False,
        access_log=False,
    )
    with suppress(KeyboardInterrupt):
        LocalServer(config).run()
    return 0
