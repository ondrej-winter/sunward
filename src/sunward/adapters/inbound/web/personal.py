"""Version personal records separately from the weather cache."""

from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sunward.features.explorer.adapters.workspace import Workspace
from sunward.features.explorer.domain import Area
from sunward.features.explorer.domain.scoring import Rule, Status
from sunward.features.explorer.domain.statistics import Metric

type Kind = Literal["search", "favourite"]


class Dates(BaseModel):
    """Preserve drafts for non-selected controls and the active stay type."""

    kind: Literal["months", "season", "fixed", "recurring"]
    months: list[int]
    continuous: bool
    season: str
    begin: str = Field(alias="from")
    until: str
    start: str
    end: str
    first: str
    last: str


class MapView(BaseModel):
    """Restore a viewport without changing the saved area."""

    shown: bool
    center: tuple[float, float]
    zoom: float
    mode: Literal["auto", "region", "cell", "town"]
    colour: Literal["metric", "score", "delta"]


class Snapshot(BaseModel):
    """Applied search only. Never persist an old answer as fresh evidence."""

    model_config = ConfigDict(extra="forbid")
    area: Area
    dates: Dates
    part: int = Field(ge=0)
    reference: str
    rules: tuple[Rule, ...]
    display: Metric
    category: Status
    name: str
    sort: Literal["name", "preference", "rank"]
    selected: str
    view: MapView
    scoring: Literal["binary-1-2-3-4-v1"]
    version: Literal[1]
    source: dict[str, object]


class PersonalItem(BaseModel):
    """A stable place identity or a named query."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    label: Annotated[str, Field(min_length=1, max_length=160)]
    payload: dict[str, object]


def _supported(item: dict[str, object]) -> bool:
    try:
        if item["kind"] == "search":
            Snapshot.model_validate(item["payload"], extra="forbid")
    except ValidationError:
        return False
    return True


def personal_api(workspace: Workspace) -> APIRouter:
    """Expose transactional item operations to the same-origin local UI."""
    router = APIRouter()

    @router.get("/api/personal")
    def items() -> list[dict[str, object]]:
        return [item | {"supported": _supported(item)} for item in workspace.items()]

    @router.put("/api/personal/{kind}/{key}")
    def put(kind: Kind, key: str, item: PersonalItem) -> list[dict[str, object]]:
        payload = (
            Snapshot.model_validate(item.payload, extra="forbid").model_dump(mode="json", by_alias=True)
            if kind == "search"
            else item.payload
        )
        if any(row["kind"] == kind and row["id"] == key and not row["supported"] for row in items()):
            msg = "This saved item belongs to a different version."
            raise HTTPException(HTTPStatus.CONFLICT, msg)
        workspace.put(kind, key, item.label, payload)
        return items()

    @router.delete("/api/personal/{kind}/{key}")
    def delete(kind: Kind, key: str) -> list[dict[str, object]]:
        workspace.delete(kind, key)
        return items()

    return router
