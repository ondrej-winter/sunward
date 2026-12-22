"""Serve the local browser client and guard its origin."""

from collections.abc import Awaitable, Callable
from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

from sunward.adapters.inbound.web.results import results_api
from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.application import Searches


def application(
    assets: Path, origin: str, coverage: Callable[[], bool], searches: Searches, workspace: Workspace
) -> FastAPI:
    """Serve the built application and its same-origin API."""
    if not (assets / "index.html").is_file():
        msg = "Missing browser assets. Run cd web && npm ci && npm run build from the repository root."
        raise ValueError(msg)
    app = FastAPI(openapi_url=None)

    @app.middleware("http")
    async def local_only(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        host = request.headers.get("host")
        if f"http://{host}" != origin or (
            request.method not in {"GET", "HEAD"} and request.headers.get("origin") != origin
        ):
            return Response(status_code=HTTPStatus.FORBIDDEN)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "frame-ancestors 'none'; script-src 'self'; worker-src 'self' blob:"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/status")
    def status() -> dict[str, bool]:
        return {"sanremo": coverage()}

    app.include_router(results_api(searches, workspace))
    app.mount("/", StaticFiles(directory=assets, html=True))
    return app
