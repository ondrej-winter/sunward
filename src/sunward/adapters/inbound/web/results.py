"""Expose bounded views of local search results."""

from dataclasses import asdict
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.application import Results, Searches
from sunward.features.explorer.domain import Area


class Defaults(BaseModel):
    """Persistent country exclusions."""

    excluded: list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]]


class ListQuery(BaseModel):
    """Client controls for a bounded result page."""

    years: int = 9
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=30, ge=1, le=500)
    sort: Literal["rank", "name"] = "rank"
    name: str = ""
    exclude: list[str] | None = None
    country: list[str] = Field(default_factory=list)
    bounds: list[float] = Field(default_factory=list)


def results_api(searches: Searches, workspace: Workspace) -> APIRouter:
    """Create the list endpoint."""
    router = APIRouter()

    @router.get("/api/defaults")
    def defaults() -> Defaults:
        return Defaults(excluded=list(workspace.exclusions()))

    @router.put("/api/defaults")
    def save(settings: Defaults) -> Defaults:
        exclusions = tuple(sorted(set(settings.excluded)))
        try:
            searches.study.validate(Area(exclusions))
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        workspace.save_exclusions(exclusions)
        return defaults()

    @router.get("/api/places")
    def places(name: Annotated[str, Query(min_length=1)]) -> list[dict[str, object]]:
        try:
            return [asdict(place) for place in searches.study.find(name)]
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc

    @router.get("/api/results")
    def results(q: Annotated[ListQuery, Query()]) -> dict[str, object]:
        years, exclude = q.years, q.exclude
        if years not in (9, 5):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "Choose nine or five Decembers.")
        try:
            exclusions = workspace.exclusions() if exclude is None else tuple(sorted(set(exclude) - {""}))
            area = Area(exclusions, tuple(q.country), tuple(q.bounds))
            key, window = searches.window(years, area)
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        return _page(q, key, area, window)

    return router


def _page(q: ListQuery, key: str, area: Area, window: Results) -> dict[str, object]:
    offset, limit = q.offset, q.limit
    towns = window.towns
    if q.name.strip():
        needle = q.name.casefold().strip()
        towns = [t for t in towns if needle in t.name.casefold()]
    if q.sort == "rank":
        towns = sorted(towns, key=lambda t: window.cells[t.cell].rank or len(window.cells) + 1)
    return {
        "result": key,
        "total": len(towns),
        "excluded": area.excluded,
        "countries": window.countries,
        "catalogue": window.catalogue,
        "unmatched": window.unmatched,
        "cells": len(window.cells),
        "ranked": window.ranked,
        "rows": [asdict(t) | asdict(window.cells[t.cell]) for t in towns[offset : offset + limit]],
    }
