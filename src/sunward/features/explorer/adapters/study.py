"""Resolve a geography into native cells and rank existing December observations."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from itertools import islice
from time import perf_counter
from typing import TYPE_CHECKING

from sunward.diagnostics import current, elapsed_ms, failure_stage
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.adapters.geonames import IFS_CUTOFF_KM, source_archive
from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.domain import Location
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.catalogue import DECEMBER_CUTOFF_KM, Catalogue, evidence, full
from sunward.features.explorer.adapters.checks import Check, checks
from sunward.features.explorer.adapters.gaps import binding
from sunward.features.explorer.adapters.weather import Observations, observe
from sunward.features.explorer.application import CellResult, Results
from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS
from sunward.features.explorer.domain.downloads import ENDPOINT, REVISION, Scope
from sunward.features.explorer.domain.measures import Measure, Reading
from sunward.features.explorer.domain.scoring import Assessment, Criteria, assess, choose, evaluate
from sunward.features.explorer.domain.statistics import Metric, Statistic, Summary, summarize

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    from sunward.features.climate.domain import Period
    from sunward.features.explorer.domain import Area, Town
    from sunward.features.explorer.domain.calendar import Occurrences


class DecemberStudy:
    """Resolve the December catalogue and validated grid binding."""

    def __init__(
        self,
        cache: ParquetCache,
        root: Path,
        geonames: Path | None,
        *,
        catalogue_date: date | None = None,
        cutoff: float = IFS_CUTOFF_KM,
    ) -> None:
        self.cache = cache
        self.root = root
        self.geonames = geonames
        self.catalogue_date = catalogue_date
        self.cutoff = cutoff
        self.files = (
            (source_archive(geonames, december=cutoff == DECEMBER_CUTOFF_KM), geonames / "countryInfo.txt")
            if geonames
            else (root / "evidence.csv", root / "cells.csv")
        )
        self.verification = ParquetCache(cache.directory.parent, cache.dataset + "-town-verification")
        self.checks: dict[str, Check] = {}
        self.evidence_files = (self.verification.directory, self.verification.directory / "town-archive.json")
        if not geonames:
            self.evidence_files += (root / "scope.json",)
        self.marker = cache.directory / "grid-archive.json"
        self._catalogue: Catalogue | None = None
        self._stamp: tuple[int, ...] = ()
        self._observation_key: object = None
        self._observations: Observations = {}

    def generation(self) -> tuple[int, ...]:
        """Track atomic publishes by directory timestamp and the source files."""
        with failure_stage("catalogue"):
            if not all(path.exists() for path in self.files):
                msg = "Missing the town catalogue. Check the GeoNames directory or the December study."
                raise ValueError(msg)
        with failure_stage("binding"):
            binding(self.cache)
        return tuple(
            path.stat().st_mtime_ns if path.exists() else 0
            for path in (*self.files, *self.evidence_files, self.marker, self.cache.directory)
        )

    def catalogue(self) -> Catalogue:
        """Reuse matching decisions until catalogue files change."""
        stamp = tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in (*self.files, *self.evidence_files))
        if self._catalogue is None or stamp != self._stamp:
            with failure_stage("catalogue"):
                data = (
                    full(self.geonames, catalogue_date=self.catalogue_date, cutoff=self.cutoff)
                    if self.geonames
                    else evidence(self.root)
                )
                self.checks = checks(self.verification, data.towns)
            for i, town in enumerate(data.towns):
                check = self.checks.get(town.id)
                if town.status == "matched" and check and check.returned != (town.cell,):
                    data.towns[i] = replace(town, status="returned_cell_mismatch")
            data.towns.sort(key=lambda t: (t.name.casefold(), t.id))
            self._catalogue = data
            self._stamp = stamp
        return self._catalogue

    def _locations(self, towns: list[Town]) -> list[Location]:
        if not self.geonames:
            try:
                points = {p.location_id: p for p in read_shortlist(self.root / "cells.csv")}
            except ValueError as exc:
                msg = "Cannot read the grid catalogue. Restore the matching study files."
                raise ValueError(msg) from exc
            if set(points) != {
                t.cell for t in self.catalogue().towns if t.status in {"matched", "returned_cell_mismatch"}
            }:
                msg = "Town evidence and grid catalogue disagree. Restore the matching study files."
                raise ValueError(msg)
            return [points[key] for key in sorted({t.cell for t in towns})]
        unique = {t.cell: t for t in towns}
        return [Location(key, key, *IfsCell.nearest(t.latitude, t.longitude).centre) for key, t in unique.items()]

    def find(self, name: str) -> list[Town]:
        """Return at most 25 matching names including unavailable places."""
        needle = name.strip().casefold()
        return list(islice((t for t in self.catalogue().towns if needle in t.name.casefold()), 25))

    def detail(self, town_id: str, group: Occurrences, window: Results, criteria: Criteria) -> dict[str, object]:
        """Read the selected town's local daily evidence independently of the ranking."""
        data = self.catalogue()
        town = next((t for t in data.towns if t.id == town_id), None)
        if not town:
            msg = "This town is unavailable in the current catalogue."
            raise ValueError(msg)
        shared = [t for t in data.towns if t.cell and t.cell == town.cell and t.id != town.id and t.status == "matched"]
        result = window.cells.get(town.cell) if town in window.towns else None
        weather = {}
        centre = None
        if town.cell:
            centre = IfsCell.nearest(town.latitude, town.longitude).centre
        if town.status == "matched" and centre:
            measures = tuple(
                dict.fromkeys(
                    [
                        criteria.display.measure,
                        *[r.metric.measure for r in criteria.rules],
                        *(
                            Measure(key)
                            for key in (
                                "pleasant_winter_days",
                                "sunshine_hours",
                                "mean_temperature_c",
                                "precipitation_mm",
                                "gloomy_run",
                            )
                        ),
                    ]
                )
            )
            point = Location(town.cell, town.cell, *centre)
            measured = self._weather([point], list(group.periods), measures)
            for index, m in enumerate(measures):
                stat = (
                    criteria.display.statistic
                    if index == 0
                    else Statistic(higher=m.key not in {"precipitation_mm", "gloomy_run"})
                )
                weather[str(index)] = {
                    "measure": m,
                    "stat": stat,
                    "reading": _cell(town.cell, group, Criteria(Metric(m, stat)), measured, (None, None)),
                }
        return {
            "town": town,
            "centre": centre,
            "revision": REVISION,
            "source": ENDPOINT,
            "check": self.checks.get(town.id),
            "shared": shared,
            "result": result,
            "weather": weather,
        }

    def scope(self, groups: tuple[Occurrences, ...], window: Results, town_id: str) -> Scope:
        """Only explicit town actions narrow the candidate set to one cell."""
        target = ""
        if town_id:
            town = next((t for t in self.catalogue().towns if t.id == town_id and t.status == "matched"), None)
            if not town:
                msg = "This town has no usable cell assignment."
                raise ValueError(msg)
            cells = {town.cell}
            target = town.cell
        else:
            cells = set(window.cells)
        if window.reference:
            cells.add(window.reference.cell)
        periods = tuple(dict.fromkeys(p for g in groups for p in g.periods))
        return Scope(
            self.cache.dataset,
            tuple(sorted(cells)),
            periods,
            town_id,
            window.reference.id if window.reference else "",
            target=target,
        )

    def _validate(self, area: Area) -> None:
        """Check requested countries against the active catalogue."""
        data = self.catalogue()
        if set(area.countries + area.excluded) - set(data.countries) - set(DEFAULT_EXCLUSIONS):
            msg = "Unknown country code."
            raise ValueError(msg)
        if data.metadata["restricted"] and not set(DEFAULT_EXCLUSIONS).issubset(area.excluded):
            msg = "Use --geonames with the full catalogue to include France or Spain."
            raise ValueError(msg)

    def _weather(self, locations: list[Location], periods: list[Period], measures: tuple[Measure, ...]) -> Observations:
        started = perf_counter()
        try:
            with failure_stage("weather"):
                return observe(self.cache, locations, periods, measures)
        finally:
            if event := current():
                event.weather_ms = elapsed_ms(started)

    def read(self, area: Area, groups: tuple[Occurrences, ...], criteria: Criteria) -> dict[Occurrences, Results]:
        """Apply town exclusions before aggregating and ranking cells."""
        self._validate(area)
        data = self.catalogue()
        selected = [t for t in data.towns if area.contains(t)]
        towns = [t for t in selected if t.status == "matched"]
        unmatched = dict(Counter(t.status for t in selected if t.status != "matched"))
        reference = next((t for t in data.towns if t.id == criteria.reference and t.status == "matched"), None)
        keys = {t.cell for t in towns}
        with failure_stage("catalogue"):
            locations = self._locations(towns + ([reference] if reference else []))
        measures = tuple(dict.fromkeys([criteria.display.measure, *(r.metric.measure for r in criteria.rules)]))
        identity = (self.generation(), area, groups, measures, reference.cell if reference else None)
        if self._observation_key != identity:
            self._observations = self._weather(locations, [p for g in groups for p in g.periods], measures)
            self._observation_key = identity
        metadata = data.metadata | {
            "dataset": self.cache.dataset,
            "revision": REVISION,
            "endpoint": ENDPOINT,
            "generation": str(identity[0]),
        }
        windows = {}
        for group in groups:
            baseline = (
                _cell(reference.cell, group, criteria, self._observations, (None, None)).summary if reference else None
            )
            cells = {key: _cell(key, group, criteria, self._observations, (reference, baseline)) for key in keys}

            windows[group] = Results(
                towns,
                cells,
                0,
                unmatched,
                metadata,
                data.countries,
                reference,
                baseline,
                groups if criteria.alternatives else (group,),
            )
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
