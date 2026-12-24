"""Serve the local browser client and guard its origin."""

import asyncio
import sqlite3
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path

import duckdb
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError


async def _failure(_request: Request, error: Exception) -> JSONResponse:
    """Keep the browser's detail field without exposing database or filesystem internals."""
    status = HTTPStatus.CONFLICT
    if isinstance(error, ValidationError):
        status = HTTPStatus.UNPROCESSABLE_ENTITY
        detail = "Check the search settings and their versions."
    elif isinstance(error, sqlite3.Error):
        detail = "Cannot read or update the personal workspace. Check the database and retry."
    elif isinstance(error, duckdb.Error):
        detail = "Cannot read the weather cache. Check the dataset and retry."
    elif isinstance(error, OSError):
        detail = "Cannot access local data. Check the configured directories and permissions."
    else:
        detail = str(error)
    return JSONResponse({"detail": detail}, status_code=status)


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

    for error in (ValueError, OSError, sqlite3.Error, duckdb.Error):
        app.add_exception_handler(error, _failure)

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
