"""Serve production assets on loopback with network isolation for Playwright."""

from dataclasses import replace
from os import getenv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from sunward.bootstrap.explorer import launch
from sunward.features.runtime_configuration.application.dtos import AppSettings
from tests.unit.test_explorer_jobs import response
from tests.unit.test_explorer_results import two_towns

OUTAGE_ATTEMPTS = 3


def main() -> int:
    """Fail closed on archive traffic in the real study and simulate one outage in scratch."""
    with TemporaryDirectory() as root:
        path = Path(root)
        study = getenv("SUNWARD_STUDY") == "1"
        geonames = getenv("SUNWARD_STUDY_GEONAMES") if study else None
        settings = AppSettings() if study else replace(two_towns(path), assets=Path("web/dist"))
        attempts = []

        def controlled(_transport, request):
            attempts.append(request.url)
            if study:
                msg = "Weather is blocked during study replay."
                raise httpx.ConnectError(msg, request=request)
            if len(attempts) <= OUTAGE_ATTEMPTS:
                return httpx.Response(503)
            return httpx.Response(200, json=response(request))

        async def controlled_async(transport, request):
            return controlled(transport, request)

        with (
            patch.object(httpx.HTTPTransport, "handle_request", controlled),
            patch.object(httpx.AsyncHTTPTransport, "handle_async_request", controlled_async),
        ):
            code = launch(
                replace(settings, port=18765),
                browser=False,
                december_study=study,
                geonames=Path(geonames) if geonames else None,
            )
        if study and attempts:
            msg = "Unexpected weather request during offline replay."
            raise RuntimeError(msg)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
