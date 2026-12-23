"""Keep viewing results independent from downloading observations."""

from http import HTTPStatus

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from sunward.features.explorer.adapters.downloads import Downloads
from sunward.features.explorer.adapters.jobs import Jobs


class Action(BaseModel):
    """Only accept server result IDs and optional explicit town IDs."""

    model_config = ConfigDict(extra="forbid")
    result: str
    town: str = ""


def downloads_api(downloads: Downloads, jobs: Jobs) -> APIRouter:
    """Expose the cost and scope of an action before any network call."""
    router = APIRouter(prefix="/api/downloads")

    @router.post("/preview")
    def estimate(action: Action) -> dict[str, object]:
        try:
            return downloads.prepare(action.result, action.town)
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc

    @router.delete("/preview/{token}")
    def decline(token: str) -> None:
        downloads.decline(token)

    @router.get("/status")
    def status() -> dict[str, object]:
        return jobs.status()

    @router.post("/start/{token}")
    def start(token: str) -> dict[str, object]:
        try:
            jobs.start(downloads.consume(token))
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        return jobs.status()

    @router.post("/pause")
    def pause() -> dict[str, object]:
        jobs.pause()
        return jobs.status()

    @router.post("/resume")
    def resume() -> dict[str, object]:
        try:
            jobs.resume()
        except ValueError as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        return jobs.status()

    return router
