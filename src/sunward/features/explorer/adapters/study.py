"""Resolve a geography into native cells and rank existing December observations."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from itertools import islice
from typing import TYPE_CHECKING

from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import Location
from sunward.features.climate.grid import IFS_GRID, IfsCell
from sunward.features.explorer.adapters.catalogue import Catalogue, evidence, full
from sunward.features.explorer.adapters.weather import Observations, observe
from sunward.features.explorer.application import CellResult, Results
from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS
from sunward.features.explorer.domain.measures import Reading
from sunward.features.explorer.domain.scoring import Assessment, Criteria, assess, choose, evaluate
from sunward.features.explorer.domain.statistics import Summary, summarize

if TYPE_CHECKING:
    from pathlib import Path

    from sunward.features.climate.adapters.cache import ParquetCache
    from sunward.features.explorer.domain import Area, Town
    from sunward.features.explorer.domain.calendar import Occurrences

REVISION = "tuks-ifs-observed-2026-12-17"
ENDPOINT = "https://meteo.tuks.cz/v1/archive"


class DecemberStudy:
    """Resolve the December catalogue and validated grid binding."""

    def __init__(self, cache: ParquetCache, root: Path, geonames: Path | None, vintage: str) -> None:
        self.cache = cache
        self.root = root
        self.geonames = geonames
        self.vintage = vintage
        self.files = (
            (geonames / "cities500.zip", geonames / "countryInfo.txt")
            if geonames
            else (root / "evidence.csv", root / "cells.csv")
        )
        self.marker = cache.directory / "grid-archive.json"
        self._catalogue: Catalogue | None = None
        self._stamp: tuple[int, ...] = ()
        self._observation_key: object = None
        self._observations: Observations = {}

    def generation(self) -> tuple[int, ...]:
        """Track atomic publishes by directory timestamp and the source files."""
        if not all(path.exists() for path in self.files):
            msg = "Missing the town catalogue. Check the GeoNames directory or the December study."
            raise ValueError(msg)
        if self.marker.exists() and json.loads(self.marker.read_text()) != {
            "source": ENDPOINT,
            "grid": IFS_GRID,
            "archive_revision": REVISION,
        }:
            msg = "This weather source or revision differs from the December study. Its coverage is separate."
            raise ValueError(msg)
        if not self.marker.exists() and self.cache.files():
            msg = "Missing grid binding. Select a compatible IFS dataset."
            raise ValueError(msg)
        return tuple(
            path.stat().st_mtime_ns if path.exists() else 0 for path in (*self.files, self.marker, self.cache.directory)
        )

    def catalogue(self) -> Catalogue:
        """Reuse matching decisions until catalogue files change."""
        stamp = tuple(f.stat().st_mtime_ns for f in self.files)
        if self._catalogue is None or stamp != self._stamp:
            data = full(self.geonames, self.vintage) if self.geonames else evidence(self.root)
            data.towns.sort(key=lambda t: (t.name.casefold(), t.id))
            self._catalogue = data
            self._stamp = stamp
        return self._catalogue

    def _locations(self, towns: list[Town]) -> list[Location]:
        if not self.geonames:
            points = {p.location_id: p for p in read_shortlist(self.root / "cells.csv")}
            if set(points) != {t.cell for t in self.catalogue().towns if t.status == "matched"}:
                msg = "Town evidence and grid catalogue disagree. Restore the matching study files."
                raise ValueError(msg)
            return [points[key] for key in sorted({t.cell for t in towns})]
        unique = {t.cell: t for t in towns}
        return [Location(key, key, *IfsCell.nearest(t.latitude, t.longitude).centre) for key, t in unique.items()]

    def find(self, name: str) -> list[Town]:
        """Return at most 25 matching names including unavailable places."""
        needle = name.strip().casefold()
        return list(islice((t for t in self.catalogue().towns if needle in t.name.casefold()), 25))

    def validate(self, area: Area) -> None:
        """Validate the entire geography before accepting defaults."""
        data = self.catalogue()
        if set(area.countries + area.excluded) - set(data.countries) - set(DEFAULT_EXCLUSIONS):
            msg = "Unknown country code."
            raise ValueError(msg)
        if data.metadata["restricted"] and not set(DEFAULT_EXCLUSIONS).issubset(area.excluded):
            msg = "Use --geonames with the full catalogue to include France or Spain."
            raise ValueError(msg)

    def read(self, area: Area, groups: tuple[Occurrences, ...], criteria: Criteria) -> dict[Occurrences, Results]:
        """Apply town exclusions before aggregating and ranking cells."""
        self.validate(area)
        data = self.catalogue()
        selected = [t for t in data.towns if area.contains(t)]
        towns = [t for t in selected if t.status == "matched"]
        unmatched = dict(Counter(t.status for t in selected if t.status != "matched"))
        reference = next((t for t in data.towns if t.id == criteria.reference and t.status == "matched"), None)
        keys = {t.cell for t in towns}
        locations = self._locations(towns + ([reference] if reference else []))
        measures = tuple(dict.fromkeys([criteria.display.measure, *(r.metric.measure for r in criteria.rules)]))
        identity = (self.generation(), area, groups, measures, reference.cell if reference else None)
        if self._observation_key != identity:
            self._observations = observe(self.cache, locations, [p for g in groups for p in g.periods], measures)
            self._observation_key = identity
        windows = {}
        for group in groups:
            baseline = (
                _cell(reference.cell, group, criteria, self._observations, (None, None)).summary if reference else None
            )
            cells = {key: _cell(key, group, criteria, self._observations, (reference, baseline)) for key in keys}

            windows[group] = Results(towns, cells, 0, unmatched, data.metadata, data.countries, reference, baseline)
        if criteria.alternatives:
            for key in keys:
                choice = choose(tuple(w.cells[key].assessment for w in windows.values()))
                for w in windows.values():
                    w.cells[key] = replace(w.cells[key], choice=choice)
        return {
            g: replace(w, ranked=_rank(w.cells, len(g.periods), higher=criteria.display.statistic.higher))
            for g, w in windows.items()
        }


def _cell(
    key: str,
    group: Occurrences,
    criteria: Criteria,
    measured: Observations,
    comparison: tuple[Town | None, Summary | None],
) -> CellResult:
    reference, baseline = comparison
    metric = criteria.display
    rows = [measured.get((key, p, metric.measure)) or Reading(None, 0, p.days, 0, 0) for p in group.periods]
    stats = summarize(tuple(p.end.year for p in group.periods), tuple(r.value for r in rows), metric.statistic)
    outcomes = tuple(
        evaluate(
            rule,
            tuple(row.value if (row := measured.get((key, p, rule.metric.measure))) else None for p in group.periods),
            tuple(
                row.value if (row := measured.get((reference.cell, p, rule.metric.measure))) else None
                for p in group.periods
            )
            if reference and rule.comparison != "absolute"
            else (),
        )
        for rule in criteria.rules
    )
    return CellResult(
        stats.value,
        None,
        sum(t.valid for t in rows),
        stats.size,
        sum(t.zero_daylight for t in rows),
        sum(t.missing_dates for t in rows),
        sum(t.missing_inputs for t in rows),
        stats,
        assess(outcomes) if group.periods else Assessment("insufficient", None, None, outcomes),
        delta=stats.value - baseline.value
        if baseline
        and stats.value is not None
        and baseline.value is not None
        and stats.size == baseline.size == len(group.periods)
        else None,
    )


def _ranks(values: list[float], *, higher: bool) -> dict[float, int]:
    ranks = {}
    for index, value in enumerate(sorted(values, reverse=higher), 1):
        ranks.setdefault(value, index)
    return ranks


def _rank(cells: dict[str, CellResult], expected: int, *, higher: bool) -> int:
    eligible = {key: c for key, c in cells.items() if c.status == "eligible"}
    values = [c.value for c in eligible.values() if c.value is not None and c.occurrences == expected]
    direct = _ranks(values, higher=higher)
    preferences = _ranks([c.score for c in eligible.values() if c.score is not None], higher=True)
    for key, c in eligible.items():
        rank = direct[c.value] if c.value is not None and c.occurrences == expected else None
        score = c.score
        cells[key] = replace(c, rank=rank, preference_rank=preferences[score] if score is not None else None)
    return len(values)
