"""Determine eligibility before awarding any preference rank."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from sunward.features.explorer.domain.statistics import COMPARE, PERCENT, Metric, summarize

WEIGHTS = {"mandatory": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
type Status = Literal["eligible", "near_miss", "insufficient"]
type Values = tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class Rule:
    """A target applied to a complete window statistic."""

    metric: Metric
    operator: str
    target: float
    importance: str

    def __post_init__(self) -> None:
        if self.importance not in WEIGHTS or self.operator not in COMPARE or not isfinite(self.target):
            msg = "Choose a valid comparison, finite target and importance."
            raise ValueError(msg)


@dataclass(frozen=True)
class Criteria:
    """Preserve direct sorting independently from eligibility and scoring."""

    display: Metric
    rules: tuple[Rule, ...] = ()


@dataclass(frozen=True, slots=True)
class Outcome:
    """An individual clause with its full configured weight."""

    actual: float | None
    met: bool | None
    weight: int
    earned: int | None
    sample: int
    hits: int | None


@dataclass(frozen=True, slots=True)
class Assessment:
    """A score bound is useful only for resolving alternative stays."""

    status: Status
    score: float | None
    ceiling: float | None
    outcomes: tuple[Outcome, ...]


def evaluate(rule: Rule, annual: Values) -> Outcome:
    """Show partial statistics without deciding the rule on a subset."""
    stats = summarize(tuple(range(len(annual))), annual, rule.metric.statistic)
    actual = stats.value
    met = COMPARE[rule.operator](actual, rule.target) if actual is not None and stats.size == len(annual) else None
    weight = WEIGHTS[rule.importance]
    return Outcome(actual, met, weight, None if met is None else weight if met else 0, stats.size, stats.hits)


def assess(outcomes: tuple[Outcome, ...]) -> Assessment:
    """Give failed requirements precedence over unresolved rules."""
    mandatory = [o.met for o in outcomes if not o.weight]
    prefs = [o for o in outcomes if o.weight]
    if False in mandatory:
        return Assessment("near_miss", None, None, outcomes)
    status: Status = "insufficient" if None in mandatory else "eligible"
    total = sum(o.weight for o in prefs)
    if not total:
        return Assessment(status, None, None, outcomes)
    ceiling = PERCENT * sum(o.weight for o in prefs if o.met is not False) / total
    score = ceiling if status == "eligible" and all(o.met is not None for o in prefs) else None
    return Assessment(status, score, ceiling, outcomes)
