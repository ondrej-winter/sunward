"""Define approved IFS work independently of the cache, HTTP client and job journal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sunward.features.climate.domain import IFS_MODEL
from sunward.features.climate.grid import IFS_GRID, IfsCell

if TYPE_CHECKING:
    from datetime import date

    from sunward.features.climate.domain import Period

MONTH_DAYS = 31
REVISION = "tuks-ifs-observed-2026-12-17"
ENDPOINT = "https://meteo.tuks.cz/v1/archive"
INTERNAL_ENDPOINT = "http://ifs-archive:8080/v1/archive"


@dataclass(frozen=True)
class Scope:
    """Immutable original scope, independent of later viewport and query changes."""

    dataset: str
    cells: tuple[str, ...]
    periods: tuple[Period, ...]
    town: str = ""
    reference: str = ""
    source: str = ENDPOINT
    revision: str = REVISION
    grid: str = IFS_GRID
    model: str = IFS_MODEL
    target: str = ""


@dataclass(frozen=True, slots=True)
class Batch:
    """A contiguous gap common to at most twenty cells."""

    cells: tuple[str, ...]
    period: Period

    @property
    def days(self) -> int:
        """Count unique requested cell-days."""
        return len(self.cells) * self.period.days


@dataclass(frozen=True)
class Plan:
    """Bind the preview to the actual requested dates and points."""

    scope: Scope
    cached: int
    missing: int
    batches: tuple[Batch, ...]

    def automatic(self) -> bool:
        """Allow one estimated gap in the opened town's cell within one calendar month."""
        cost = self.summary()
        if not self.scope.town or not cost["bytes"] or not cost["seconds"] or len(self.batches) != 1:
            return False
        periods = self.scope.periods
        months = {(d.year, d.month) for period in periods for d in (period.start, period.end)}
        return len(months) == 1 and self.batches[0].cells == (self.scope.target,)

    def summary(self) -> dict[str, object]:
        """Return unique cell-days and serial request estimates before retries.

        Byte and second ranges are unknown when any batch exceeds 31 days.
        """
        requests = len(self.batches)
        known = all(b.period.days <= MONTH_DAYS for b in self.batches)
        return {
            "cells": len(set(self.scope.cells)),
            "periods": self.scope.periods,
            "town": self.scope.town,
            "reference": self.scope.reference,
            "dataset": self.scope.dataset,
            "revision": self.scope.revision,
            "source": self.scope.source,
            "cached": self.cached,
            "missing": self.missing,
            "requests": requests,
            "bytes": [self.missing * 45, self.missing * 100 + requests * 1000] if known else None,
            "seconds": [requests * 0.1, requests * 2.5] if known else None,
        }

    def validate_approval(self) -> None:
        """Reject inconsistent or repeated cell-days before accepting a persisted approval.

        Scope periods may overlap. Batches must partition the originally missing
        days, so counting a day twice would overstate the authorized work.
        """
        cells = set(self.scope.cells)
        for key in cells:
            IfsCell.from_id(key)
        days = {day for period in self.scope.periods for day in period.dates()}
        if (
            not self.missing
            or self.cached + self.missing != len(cells) * len(days)
            or sum(batch.days for batch in self.batches) != self.missing
        ):
            msg = "Inconsistent download scope."
            raise ValueError(msg)
        ends: dict[str, date] = {}
        for batch in sorted(self.batches, key=lambda b: b.period.start):
            if not batch.cells or not cells.issuperset(batch.cells) or not days.issuperset(batch.period.dates()):
                msg = "Invalid download batch."
                raise ValueError(msg)
            for key in batch.cells:
                if key in ends and batch.period.start <= ends[key]:
                    msg = "Download batches overlap."
                    raise ValueError(msg)
                ends[key] = batch.period.end


def contained(current: Plan, approved: Plan) -> bool:
    """Reject expansion even if a different area now has identical gap totals."""
    if current.scope != approved.scope or current.missing > approved.missing:
        return False
    if current.batches == approved.batches:
        return True
    allowed: dict[str, list[Period]] = {}
    for batch in approved.batches:
        for cell in batch.cells:
            allowed.setdefault(cell, []).append(batch.period)
    return all(
        any(p.start <= b.period.start <= b.period.end <= p.end for p in allowed.get(key, ()))
        for b in current.batches
        for key in b.cells
    )
