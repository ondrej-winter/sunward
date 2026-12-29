"""Keep viewing results independent from downloading observations."""

from http import HTTPStatus

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

lazy from sunward.features.explorer.adapters.downloads import Downloads
lazy from sunward.features.explorer.adapters.jobs import Jobs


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
        return downloads.prepare(action.result, action.town)

    @router.post("/open")
    def opened(action: Action) -> dict[str, object]:
        if not action.town:
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "Open one town.")
        proposal = estimate(action)
        automatic = bool(proposal["eligible_for_automatic"]) and jobs.status()["state"] in {
            "idle",
            "complete",
            "cancelled",
        }
        if automatic:
            start(str(proposal["token"]))
        return proposal | {"automatic": automatic}

    @router.delete("/preview/{token}")
    def decline(token: str) -> None:
        downloads.decline(token)

    @router.post("/start/{token}")
    def start(token: str) -> dict[str, object]:
        jobs.start(downloads.consume(token))
        return jobs.status()

    _controls(router, jobs)
    return router


def _controls(router: APIRouter, jobs: Jobs) -> None:

    @router.get("/status")
    def status() -> dict[str, object]:
        return jobs.status()

    @router.post("/discard")
    def discard() -> dict[str, object]:
        jobs.discard()
        return jobs.status()

    @router.post("/pause")
    def pause() -> dict[str, object]:
        jobs.pause()
        return jobs.status()

    @router.post("/resume")
    def resume() -> dict[str, object]:
        jobs.resume()
        return jobs.status()
