"""Serve the local browser client and guard its origin."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles


def application(
    assets: Path, origin: str, coverage: Callable[[], bool], api: APIRouter, stop: Callable[[], None]
) -> FastAPI:
    """Serve the built application and its same-origin API."""
    if not (assets / "index.html").is_file():
        msg = "Missing browser assets. Run cd web && npm ci && npm run build from the repository root."
        raise ValueError(msg)

    @asynccontextmanager
    async def lifetime(_app: FastAPI) -> AsyncGenerator[None]:
        try:
            yield
        finally:
            await asyncio.to_thread(stop)

    app = FastAPI(openapi_url=None, lifespan=lifetime)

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

    app.include_router(api)
    app.mount("/", StaticFiles(directory=assets, html=True))
    return app
