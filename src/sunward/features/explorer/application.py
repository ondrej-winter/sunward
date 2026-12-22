"""Read and page a consistent, cell-ranked search result."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

if TYPE_CHECKING:
    from collections.abc import Hashable


@dataclass(frozen=True, slots=True)
class Town:
    """One catalogue identity mapped to a native grid cell."""

    id: str
    name: str
    country: str
    cell: str
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class CellResult:
    """One metric, evaluated once per native cell and window."""

    value: float | None
    rank: int | None
    days: int
    occurrences: int
    zero_daylight: int


@dataclass(frozen=True)
class Results:
    """Keep distinct identities even when many towns share a rank."""

    towns: list[Town]
    cells: dict[str, CellResult]
    ranked: int


class Study(Protocol):
    """Provide one consistent read of both December windows."""

    def generation(self) -> Hashable:
        """Identify changes to source, catalogue or published observations."""
        ...

    def read(self) -> dict[int, Results]:
        """Aggregate the two windows together."""
        ...


class Searches:
    """Share a bounded latest snapshot between page and sort requests."""

    def __init__(self, study: Study) -> None:
        self.study = study
        self._lock = Lock()
        self._generation: Hashable | None = None
        self._windows: dict[int, Results] = {}
        self._id = ""

    def window(self, years: int) -> tuple[str, Results]:
        """Read a fresh window or reuse the last coherent generation."""
        with self._lock:
            generation = self.study.generation()
            if generation != self._generation:
                windows = self.study.read()
                if self.study.generation() != generation:
                    msg = "Weather data changed during analysis. Retry the search."
                    raise ValueError(msg)
                self._windows = windows
                self._generation = generation
                self._id = uuid4().hex
            return f"{self._id}-{years}", self._windows[years]
