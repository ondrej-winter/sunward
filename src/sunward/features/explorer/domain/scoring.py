"""Determine eligibility before awarding any preference rank."""

from dataclasses import dataclass
from math import fsum, isfinite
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
    comparison: Literal["absolute", "means", "wins"] = "absolute"
    frequency: float = 50
    frequency_op: str = ">="

    def __post_init__(self) -> None:
        if not 0 <= self.frequency <= PERCENT or self.frequency_op not in COMPARE:
            msg = "Choose a frequency from 0 to 100 and a valid comparison."
            raise ValueError(msg)
        if self.importance not in WEIGHTS or self.operator not in COMPARE or not isfinite(self.target):
            msg = "Choose a valid comparison, finite target and importance."
            raise ValueError(msg)


@dataclass(frozen=True)
class Criteria:
    """Preserve direct sorting independently from eligibility and scoring."""

    display: Metric
    rules: tuple[Rule, ...] = ()
    reference: str = "3167777"
    alternatives: bool = False


@dataclass(frozen=True, slots=True)
class Outcome:
    """An individual clause with its full configured weight."""

    actual: float | None
    met: bool | None
    weight: int
    earned: int | None
    sample: int
    hits: int | None
    differences: Values = ()
    candidate: Values = ()
    baseline: Values = ()


@dataclass(frozen=True, slots=True)
class Assessment:
    """A score bound is useful only for resolving alternative stays."""

    status: Status
    score: float | None
    ceiling: float | None
    outcomes: tuple[Outcome, ...]


def evaluate(rule: Rule, annual: Values, reference: Values = ()) -> Outcome:
    """Show partial statistics without deciding the rule on a subset."""
    if rule.comparison != "absolute":
        return _relative(rule, annual, reference or (None,) * len(annual))
    stats = summarize(tuple(range(len(annual))), annual, rule.metric.statistic)
    actual = stats.value
    met = COMPARE[rule.operator](actual, rule.target) if actual is not None and stats.size == len(annual) else None
    weight = WEIGHTS[rule.importance]
    return Outcome(actual, met, weight, None if met is None else weight if met else 0, stats.size, stats.hits)


def _relative(rule: Rule, annual: Values, reference: Values) -> Outcome:
    # Both vectors are looked up against the identical ordered UTC periods.
    differences = tuple(
        a - b if a is not None and b is not None else None for a, b in zip(annual, reference, strict=True)
    )
    pairs = [(a, b) for a, b in zip(annual, reference, strict=True) if a is not None and b is not None]
    size = len(pairs)
    hits = None
    actual = None
    met = None
    if rule.comparison == "wins":
        hits = sum(COMPARE[rule.operator](d, rule.target) for d in differences if d is not None)
        if size:
            actual = PERCENT * hits / size
            if size == len(annual):
                met = COMPARE[rule.frequency_op](actual, rule.frequency)
    elif size == len(annual) and size:
        actual = fsum(a for a, _ in pairs) / size - fsum(b for _, b in pairs) / size
        met = COMPARE[rule.operator](actual, rule.target)
    weight = WEIGHTS[rule.importance]
    return Outcome(
        actual, met, weight, None if met is None else weight if met else 0, size, hits, differences, annual, reference
    )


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


@dataclass(frozen=True, slots=True)
class Choice:
    """Overall decision plus month indexes into a single observation window."""

    status: Status
    score: float | None
    passing: tuple[int, ...]
    winners: tuple[int, ...]
    ties: tuple[int, ...]
    months: tuple[Assessment, ...]


def choose(months: tuple[Assessment, ...]) -> Choice:
    """Resolve alternatives without mixing their contributions or imputing gaps."""
    passing = tuple(i for i, m in enumerate(months) if m.status == "eligible")
    if not passing:
        status: Status = "insufficient" if any(m.status == "insufficient" for m in months) else "near_miss"
        return Choice(status, None, (), (), (), months)
    best = max((m.score for m in months if m.score is not None), default=None)
    if best is None:
        return Choice("eligible", None, passing, (), (), months)
    winners = tuple(i for i, m in enumerate(months) if m.score == best)
    unresolved = {i: m.ceiling for i, m in enumerate(months) if m.score is None and m.ceiling is not None}
    ties = tuple(i for i, limit in unresolved.items() if limit == best)
    score = None if any(limit > best for limit in unresolved.values()) else best
    return Choice("eligible", score, passing, winners, ties, months)
