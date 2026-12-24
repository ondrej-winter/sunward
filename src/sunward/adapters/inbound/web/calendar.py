"""Decode the explorer date controls for both preview and execution."""

from dataclasses import asdict, dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from sunward.features.climate.domain import IFS_START
from sunward.features.explorer.domain.calendar import Occurrences, Stay, last_day


@dataclass(frozen=True)
class Calendar:
    """A window, its alternative stays and the chosen direct-sort series."""

    groups: tuple[Occurrences, ...]
    part: int
    batch: tuple[Occurrences, ...]

    def response(self) -> dict[str, object]:
        """Describe elapsed UTC dates without inferring weather coverage."""
        return {
            "groups": [asdict(g) | {"days": g.days} for g in self.groups],
            "part": self.part,
            "earliest": IFS_START,
            "latest": last_day(),
        }


class DateQuery(BaseModel, extra="forbid"):
    """Use a preset or a custom window and one type of stay."""

    years: int = 9
    first: int | None = None
    last: int | None = None
    month: list[int] = Field(default_factory=lambda: [12])
    continuous: bool = False
    start: str = ""
    end: str = ""
    fixed: bool = False
    part: int = Field(default=0, ge=0)

    def calendar(self) -> Calendar:
        """Reject invalid dates and share the preset comparison scan."""
        if self.years not in (9, 5) or (self.first is None) != (self.last is None):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "Choose a window or supply both years.")
        stay = Stay(tuple(self.month), self.continuous, self.start, self.end, self.fixed)
        try:
            groups = stay.preview(
                self.first if self.first is not None else 2026 - self.years,
                self.last if self.last is not None else 2025,
            )
        except ValueError as exc:
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from exc
        if self.part >= len(groups):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "Choose a listed stay.")
        batch = groups
        if self.first is None and stay == Stay():
            batch = stay.preview(2017, 2025) + stay.preview(2021, 2025)
        return Calendar(groups, self.part, batch)


router = APIRouter()


@router.get("/api/preview")
def preview(query: Annotated[DateQuery, Query()]) -> dict[str, object]:
    """Preview without reading observations or starting retrieval."""
    return query.calendar().response()
