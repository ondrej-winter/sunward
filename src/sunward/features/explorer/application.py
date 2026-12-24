"""Read and page a consistent, cell-ranked search result."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from threading import Lock
from time import perf_counter
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

from sunward.diagnostics import current, elapsed_ms

if TYPE_CHECKING:
    from collections.abc import Hashable

    from sunward.features.explorer.domain import Area, Town
    from sunward.features.explorer.domain.calendar import Occurrences
    from sunward.features.explorer.domain.scoring import Assessment, Choice, Criteria, Status
    from sunward.features.explorer.domain.statistics import Summary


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
    assessment: Assessment
    preference_rank: int | None = None
    delta: float | None = None
    choice: Choice | None = None

    @property
    def status(self) -> Status:
        """Filter across all alternatives even during a direct sort."""
        return (self.choice or self.assessment).status

    @property
    def score(self) -> float | None:
        """Expose a stable best score independently from the displayed metric."""
        return (self.choice or self.assessment).score


@dataclass(frozen=True)
class Results:
    """Keep distinct identities even when many towns share a rank."""

    towns: list[Town]
    cells: dict[str, CellResult]
    ranked: int
    unmatched: dict[str, int]
    catalogue: dict[str, object]
    countries: list[str]
    reference: Town | None
    baseline: Summary | None
    groups: tuple[Occurrences, ...]

    @cached_property
    def categories(self) -> dict[str, list[Town]]:
        """Partition the alphabetic catalogue once per search."""
        groups: dict[str, list[Town]] = {"eligible": [], "near_miss": [], "insufficient": []}
        for town in self.towns:
            groups[self.cells[town.cell].status].append(town)
        return groups

    @cached_property
    def counts(self) -> dict[str, dict[str, int]]:
        """Count cells separately from represented towns."""
        cells: Counter[str] = Counter(c.status for c in self.cells.values())
        return {k: {"towns": len(towns), "cells": cells[k]} for k, towns in self.categories.items()}


class Study(Protocol):
    """Provide one consistent read of the requested intervals."""

    def generation(self) -> Hashable:
        """Identify changes to source, catalogue or published observations."""
        ...

    def detail(self, town_id: str, group: Occurrences, window: Results, criteria: Criteria) -> dict[str, object]:
        """Look up local evidence for a town, including a withheld assignment."""
        ...

    def validate(self, area: Area) -> None:
        """Reject unavailable country choices."""
        ...

    def find(self, name: str) -> list[Town]:
        """Resolve names independently of candidate filters."""
        ...

    def read(self, area: Area, groups: tuple[Occurrences, ...], criteria: Criteria) -> dict[Occurrences, Results]:
        """Aggregate related windows together."""
        ...


class Searches:
    """Share a bounded latest snapshot between page and sort requests."""

    def __init__(self, study: Study) -> None:
        self.study = study
        self.publication = Lock()
        self._generation: tuple[Hashable, Area, tuple[Occurrences, ...], Criteria] | None = None
        self._windows: dict[Occurrences, Results] = {}
        self._id = ""

    def window(
        self, area: Area, groups: tuple[Occurrences, ...], criteria: Criteria, selected: Occurrences
    ) -> tuple[str, Results]:
        """Read a fresh window or reuse the last coherent generation."""
        started = perf_counter()
        with self.publication:
            event = current()
            if event:
                event.wait_ms = elapsed_ms(started)
            generation = (self.study.generation(), area, groups, criteria)
            if event:
                event.snapshot = "hit" if generation == self._generation else "rebuild"
            if generation != self._generation:
                windows = self.study.read(area, groups, criteria)
                if self.study.generation() != generation[0]:
                    msg = "Weather data changed during analysis. Retry the search."
                    raise ValueError(msg)
                self._windows = windows
                self._generation = generation
                self._id = uuid4().hex
            return f"{self._id}-{groups.index(selected)}", self._windows[selected]

    def snapshot(self, key: str) -> tuple[Occurrences, Results, Criteria]:
        """Resolve the same generation used by a visible result page."""
        with self.publication:
            if self._generation and self.study.generation() == self._generation[0]:
                for index, group in enumerate(self._generation[2]):
                    if key == f"{self._id}-{index}":
                        return group, self._windows[group], self._generation[3]
            msg = "Results have changed. Refresh your search."
            raise ValueError(msg)

    def detail(self, key: str, town_id: str) -> dict[str, object]:
        """Reject evidence if it changed while reading a detail panel."""
        result = self.study.detail(town_id, *self.snapshot(key))
        self.snapshot(key)
        return result
