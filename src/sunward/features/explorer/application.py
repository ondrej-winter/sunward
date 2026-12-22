"""Read and page a consistent, cell-ranked search result."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

if TYPE_CHECKING:
    from collections.abc import Hashable

    from sunward.features.explorer.domain import Area, Town
    from sunward.features.explorer.domain.calendar import Occurrences
    from sunward.features.explorer.domain.statistics import Metric, Summary


@dataclass(frozen=True, slots=True)
class CellResult:
    """One metric, evaluated once per native cell and window."""

    value: float | None
    rank: int | None
    days: int
    occurrences: int
    zero_daylight: int
    missing_dates: int
    missing_inputs: int
    summary: Summary


@dataclass(frozen=True)
class Results:
    """Keep distinct identities even when many towns share a rank."""

    towns: list[Town]
    cells: dict[str, CellResult]
    ranked: int
    unmatched: dict[str, int]
    catalogue: dict[str, object]
    countries: list[str]


class Study(Protocol):
    """Provide one consistent read of the requested intervals."""

    def generation(self) -> Hashable:
        """Identify changes to source, catalogue or published observations."""
        ...

    def validate(self, area: Area) -> None:
        """Reject unavailable country choices."""
        ...

    def find(self, name: str) -> list[Town]:
        """Resolve names independently of candidate filters."""
        ...

    def read(self, area: Area, groups: tuple[Occurrences, ...], metric: Metric) -> dict[Occurrences, Results]:
        """Aggregate related windows together."""
        ...


class Searches:
    """Share a bounded latest snapshot between page and sort requests."""

    def __init__(self, study: Study) -> None:
        self.study = study
        self._lock = Lock()
        self._generation: Hashable | None = None
        self._windows: dict[Occurrences, Results] = {}
        self._id = ""

    def window(
        self, area: Area, groups: tuple[Occurrences, ...], metric: Metric, selected: Occurrences
    ) -> tuple[str, Results]:
        """Read a fresh window or reuse the last coherent generation."""
        with self._lock:
            generation = (self.study.generation(), area, groups, metric)
            if generation != self._generation:
                windows = self.study.read(area, groups, metric)
                if self.study.generation() != generation[0]:
                    msg = "Weather data changed during analysis. Retry the search."
                    raise ValueError(msg)
                self._windows = windows
                self._generation = generation
                self._id = uuid4().hex
            return f"{self._id}-{groups.index(selected)}", self._windows[selected]
