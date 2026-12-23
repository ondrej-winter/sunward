"""Expose bounded views of local search results."""

import sqlite3
from dataclasses import asdict
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, TypeAdapter

from sunward.adapters.inbound.web.calendar import DateQuery
from sunward.adapters.inbound.web.calendar import router as calendar_router
from sunward.adapters.inbound.web.map import map_api
from sunward.adapters.inbound.web.personal import personal_api
from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.application import Results, Searches
from sunward.features.explorer.domain import Area
from sunward.features.explorer.domain.measures import DEFINITIONS, FIELDS, OPERATORS, Measure
from sunward.features.explorer.domain.scoring import Criteria, Rule, Status
from sunward.features.explorer.domain.statistics import Metric, Statistic

RULES = TypeAdapter(tuple[Rule, ...])
STAT = TypeAdapter(Statistic)
MEASURE = TypeAdapter(Measure)


class Defaults(BaseModel):
    """Persistent country exclusions."""

    excluded: list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]]


class ListQuery(DateQuery):
    """Client controls for a bounded result page."""

    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=30, ge=1, le=500)
    sort: Literal["rank", "name", "preference"] = "rank"
    category: Status = "eligible"
    reference: str = "3167777"
    rules: str = "[]"
    name: str = ""
    measure: str = "{}"
    stat: str = "{}"
    exclude: list[str] | None = None
    country: list[str] = Field(default_factory=list)
    bounds: list[float] = Field(default_factory=list)


def results_api(searches: Searches, workspace: Workspace) -> APIRouter:
    """Create the list endpoint."""
    router = APIRouter()
    router.include_router(calendar_router)
    router.include_router(map_api(searches))
    router.include_router(personal_api(workspace))

    @router.get("/api/measures")
    def measures() -> dict[str, object]:
        return {"definitions": DEFINITIONS, "fields": FIELDS, "operators": OPERATORS}

    router.include_router(_settings(searches, workspace))

    @router.get("/api/places")
    def places(name: Annotated[str, Query(min_length=1)]) -> list[dict[str, object]]:
        try:
            return [asdict(place) for place in searches.study.find(name)]
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc

    @router.get("/api/details/{key}/{town_id}")
    def detail(key: str, town_id: str) -> dict[str, object]:
        try:
            return searches.detail(key, town_id)
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc

    @router.get("/api/results")
    def results(q: Annotated[ListQuery, Query()]) -> dict[str, object]:
        return search(q)

    @router.post("/api/results")
    def search(q: ListQuery) -> dict[str, object]:
        # A saved search with many rules can exceed a browser's URL limit.
        calendar = q.calendar()
        exclude = q.exclude
        try:
            exclusions = workspace.exclusions() if exclude is None else tuple(sorted(set(exclude) - {""}))
            area = Area(exclusions, tuple(q.country), tuple(q.bounds))
            measure = MEASURE.validate_json(q.measure)
            stat = STAT.validate_json(q.stat)
            criteria = Criteria(
                Metric(measure, stat), RULES.validate_json(q.rules), q.reference, alternatives=len(calendar.groups) > 1
            )
            key, window = searches.window(area, calendar.batch, criteria, calendar.groups[calendar.part])
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        return _page(q, key, area, window) | {
            "calendar": calendar.response(),
            "measure": asdict(measure),
            "stat": asdict(stat),
        }

    return router


def _page(q: ListQuery, key: str, area: Area, window: Results) -> dict[str, object]:
    offset, limit = q.offset, q.limit
    towns = window.categories[q.category]
    if q.name.strip():
        needle = q.name.casefold().strip()
        towns = [t for t in towns if needle in t.name.casefold()]
    if q.sort == "rank":
        towns = sorted(towns, key=lambda t: window.cells[t.cell].rank or len(window.cells) + 1)
    if q.sort == "preference":
        towns = sorted(towns, key=lambda t: window.cells[t.cell].preference_rank or len(window.cells) + 1)
    return {
        "reference": asdict(window.reference) if window.reference else None,
        "baseline": asdict(window.baseline) if window.baseline else None,
        "counts": window.counts,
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


def _settings(searches: Searches, workspace: Workspace) -> APIRouter:
    router = APIRouter()

    @router.get("/api/defaults")
    def defaults() -> Defaults:
        return Defaults(excluded=list(workspace.exclusions()))

    @router.put("/api/defaults")
    def save(settings: Defaults) -> Defaults:
        exclusions = tuple(sorted(set(settings.excluded)))
        try:
            searches.study.validate(Area(exclusions))
            workspace.save_exclusions(exclusions)
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        return defaults()

    return router
