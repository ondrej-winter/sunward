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
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from sunward.diagnostics import Event, current, observe


async def _failure(_request: Request, error: Exception) -> JSONResponse:
    """Keep the browser's detail field without exposing database or filesystem internals."""
    cause = None
    status = HTTPStatus.CONFLICT
    if isinstance(error, ValidationError):
        status = HTTPStatus.UNPROCESSABLE_ENTITY
        detail = "Check the search settings and their versions."
    elif isinstance(error, sqlite3.Error):
        cause = "workspace"
        detail = "Cannot read or update the personal workspace. Check the database and retry."
    elif isinstance(error, duckdb.Error):
        cause = "weather"
        detail = "Cannot read the weather cache. Check the dataset and retry."
    elif isinstance(error, OSError):
        cause = "filesystem"
        detail = "Cannot access local data. Check the configured directories and permissions."
    else:
        detail = str(error)
    if cause and (event := current()):
        event.cause = cause
    return JSONResponse({"detail": detail}, status_code=status)


def _template(request: Request) -> str:
    route = request.scope.get("route")
    return route.path if isinstance(route, APIRoute) else "unmatched"


def _outcome(event: Event, status: int) -> str:
    if status == HTTPStatus.OK and event.cause == "coverage_check":
        return "degraded"
    if status == HTTPStatus.CONFLICT and event.cause in {None, "lock"}:
        return "conflict"
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR or event.cause is not None:
        return "failed"
    if status >= HTTPStatus.BAD_REQUEST:
        return "rejected"
    return "skip" if event.operation == "/api/downloads/status" else "success"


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

    @app.middleware("http")
    async def dispatch(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if not request.url.path.startswith("/api/"):
            return await local_only(request, call_next)
        with observe(Event("sunward.http", "unmatched")) as event:
            event.method = request.method if request.method in {"GET", "POST", "PUT", "DELETE", "HEAD"} else "other"
            try:
                response = await local_only(request, call_next)
            finally:
                event.operation = _template(request)
            event.status = response.status_code
            event.outcome = _outcome(event, response.status_code)
            return response

    @app.get("/api/status")
    def status() -> dict[str, bool]:
        return {"sanremo": coverage()}

    app.include_router(api)
    app.mount("/", StaticFiles(directory=assets, html=True))
    return app
