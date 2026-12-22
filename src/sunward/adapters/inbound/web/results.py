"""Expose bounded views of local search results."""

from dataclasses import asdict
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from sunward.features.explorer.application import Searches


def results_api(searches: Searches) -> APIRouter:
    """Create the list endpoint."""
    router = APIRouter()

    @router.get("/api/results")
    def results(
        years: int = 9,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 30,
        sort: Literal["rank", "name"] = "rank",
        name: str = "",
    ) -> dict[str, object]:
        if years not in (9, 5):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "Choose nine or five Decembers.")
        try:
            key, window = searches.window(years)
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc
        towns = window.towns
        if name.strip():
            needle = name.casefold().strip()
            towns = [t for t in towns if needle in t.name.casefold()]
        if sort == "rank":
            towns = sorted(towns, key=lambda t: window.cells[t.cell].rank or len(window.cells) + 1)
        return {
            "result": key,
            "total": len(towns),
            "cells": len(window.cells),
            "ranked": window.ranked,
            "rows": [asdict(t) | asdict(window.cells[t.cell]) for t in towns[offset : offset + limit]],
        }

    return router
