"""Historical summaries over equally weighted complete occurrences."""

from dataclasses import dataclass
from math import floor, fsum, isfinite, sqrt
from operator import eq, ge, gt, le, lt
from statistics import median
from typing import Literal

lazy from sunward.features.explorer.domain.measures import Measure

Method = Literal["mean", "median", "best", "worst", "percentile", "frequency"]
COMPARE = {">=": ge, ">": gt, "<=": le, "<": lt, "=": eq}
PERCENT = 100


@dataclass(frozen=True, slots=True)
class Statistic:
    """Summarize the annual measure, retaining the user's favourable direction."""

    method: Method = "mean"
    higher: bool = True
    percentile: float = 90
    operator: str = ">="
    target: float = 2

    def __post_init__(self) -> None:
        if not 0 <= self.percentile <= PERCENT or not isfinite(self.target) or self.operator not in COMPARE:
            msg = "Choose a valid percentile, comparison and finite target."
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Metric:
    """Selected period measure and window statistic."""

    measure: Measure
    statistic: Statistic


@dataclass(frozen=True, slots=True)
class Summary:
    """Partial samples are displayable even when a rule must remain unknown."""

    annual: tuple[float | None, ...]
    size: int
    value: float | None
    best_years: tuple[int, ...]
    worst_years: tuple[int, ...]
    deviation: float | None
    hits: int | None


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = (len(values) - 1) * percentile / PERCENT
    low = floor(index)
    high = min(low + 1, len(values) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


def summarize(years: tuple[int, ...], annual: tuple[float | None, ...], stat: Statistic) -> Summary:
    """Compute population deviation and tied extrema without rounding."""
    values = [v for v in annual if v is not None]
    count = len(values)
    if not values:
        return Summary(annual, 0, None, (), (), None, None)
    best, worst = max(values), min(values)
    if not stat.higher:
        best, worst = worst, best
    mean = fsum(values) / count
    deviation = sqrt(fsum((v - mean) ** 2 for v in values) / count)
    hits = None
    match stat.method:
        case "mean":
            result = mean
        case "median":
            result = median(values)
        case "best":
            result = best
        case "worst":
            result = worst
        case "percentile":
            result = _percentile(values, stat.percentile)
        case "frequency":
            hits = sum(COMPARE[stat.operator](v, stat.target) for v in values)
            result = hits * PERCENT / count
    return Summary(
        annual,
        count,
        result,
        tuple(y for y, v in zip(years, annual, strict=True) if v == best),
        tuple(y for y, v in zip(years, annual, strict=True) if v == worst),
        deviation,
        hits,
    )
