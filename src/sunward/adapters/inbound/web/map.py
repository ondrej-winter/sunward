"""Produce bounded map layers from an existing immutable result."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from http import HTTPStatus
from math import floor
from statistics import fmean
from typing import TYPE_CHECKING, Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.domain import Area
from sunward.features.explorer.domain.scoring import Status  # noqa: TC001 - resolved by Pydantic

if TYPE_CHECKING:
    from sunward.features.explorer.application import CellResult, Results, Searches
    from sunward.features.explorer.domain import Town

LIMIT = 1500


class View(BaseModel):
    """Viewport controls are independent of the applied candidate area."""

    bounds: list[float] = Field(min_length=4, max_length=4)
    layer: Literal["region", "cell", "town"] = "region"
    colour: Literal["metric", "score", "delta"] = "metric"
    category: Status = "eligible"
    name: str = ""
    selected: str = ""
    offset: int = Field(default=0, ge=0)


@lru_cache(maxsize=60000)
def _centre(cell: str) -> tuple[float, float]:
    row, column = cell.split(":")[-2:]
    return IfsCell(int(row), int(column)).centre


def _value(q: View, cell: CellResult, expected: int) -> float | None:
    if q.colour == "score":
        return cell.score
    if q.colour == "delta":
        return cell.delta
    return cell.value if cell.occurrences == expected else None


def _bins(bounds: list[float], values: dict[str, float | None]) -> list[dict[str, object]]:
    south, west, north, east = bounds
    step = max((north - south) / 20, (east - west) / 38, 0.125)
    grouped: dict[tuple[int, int], list[str]] = defaultdict(list)
    for cell in values:
        lat, lon = _centre(cell)
        grouped[floor(lat / step), floor(lon / step)].append(cell)
    points: list[dict[str, object]] = []
    for cells in grouped.values():
        samples = [v for c in cells if (v := values[c]) is not None]
        coords = [_centre(c) for c in cells]
        points.append(
            {
                "lat": fmean(p[0] for p in coords),
                "lon": fmean(p[1] for p in coords),
                "value": fmean(samples) if samples else None,
                "count": len(samples),
                "missing": len(cells) - len(samples),
            }
        )
    return points


def _point(town: Town, result: CellResult, value: float | None, *, native: bool) -> dict[str, object]:
    lat, lon = _centre(town.cell) if native else (town.latitude, town.longitude)
    return {
        "id": town.id,
        "name": town.name,
        "country": town.country,
        "cell": town.cell,
        "lat": lat,
        "lon": lon,
        "value": value,
        "winners": result.choice.winners if result.choice else (),
        "ties": result.choice.ties if result.choice else (),
        "score": result.score,
    }


def _features(q: View, window: Results, expected: int) -> dict[str, object]:
    area = Area((), (), tuple(q.bounds))
    needle = q.name.casefold().strip()
    visible = [
        t for t in window.categories[q.category] if area.contains(t) and (not needle or needle in t.name.casefold())
    ]
    cells = {t.cell: t for t in reversed(visible)}
    values = {key: _value(q, window.cells[key], expected) for key in cells}
    if q.layer == "region":
        points = _bins(q.bounds, values)
        total = len(points)
    else:
        items = visible if q.layer == "town" else list(cells.values())
        total = len(items)
        points = [
            _point(t, window.cells[t.cell], values[t.cell], native=q.layer == "cell")
            for t in items[q.offset : q.offset + LIMIT]
        ]
    selected = next((t for t in window.towns if t.id == q.selected), None) if q.selected else None
    samples = [v for v in values.values() if v is not None]
    return {
        "cells": len(cells),
        "missing": len(cells) - len(samples),
        "towns": len(visible),
        "points": points,
        "selected": selected,
        "total": total,
        "limit": LIMIT,
        "min": min(samples, default=None),
        "max": max(samples, default=None),
    }


def map_api(searches: Searches) -> APIRouter:
    """Resolve map values from the same search generation as list and details."""
    router = APIRouter()

    @router.get("/api/map/{key}")
    def viewport(key: str, q: Annotated[View, Query()]) -> dict[str, object]:
        try:
            group, window, _ = searches.snapshot(key)
            return _features(q, window, len(group.periods))
        except (ValueError, OSError) as exc:
            raise HTTPException(HTTPStatus.CONFLICT, str(exc)) from exc

    return router
