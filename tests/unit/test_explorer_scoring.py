from dataclasses import replace

import pytest

from sunward.features.explorer.adapters.study import _ranks
from sunward.features.explorer.domain.measures import Measure
from sunward.features.explorer.domain.scoring import Rule, assess, evaluate
from sunward.features.explorer.domain.statistics import Metric, Statistic

DAYS = Metric(Measure(), Statistic())
HIGH = Rule(DAYS, ">=", 2, "high")
LOW = Rule(DAYS, "<", 2, "low")
MUST = Rule(DAYS, ">=", 2, "mandatory")


def test_weighted_contributions_and_precedence() -> None:
    passing = assess((evaluate(HIGH, (2,)), evaluate(LOW, (2,))))
    assert (passing.status, passing.score) == ("eligible", 75)
    assert [rule.earned for rule in passing.outcomes] == [3, 0]
    opposite = assess((evaluate(HIGH, (1,)), evaluate(LOW, (1,))))
    assert (opposite.status, opposite.score) == ("eligible", 25)
    swapped = assess((evaluate(replace(HIGH, importance="low"), (1,)), evaluate(replace(LOW, importance="high"), (1,))))
    assert swapped.score == passing.score
    unknown = evaluate(MUST, (2, None))
    miss = assess((evaluate(MUST, (1,)), unknown, evaluate(replace(LOW, importance="critical"), (1,))))
    assert (miss.status, miss.score) == ("near_miss", None)
    assert assess((unknown,)).status == "insufficient"
    unscored = assess((evaluate(MUST, (2,)), evaluate(HIGH, (None,)), evaluate(LOW, (2,))))
    assert (unscored.status, unscored.score, unscored.ceiling) == ("eligible", None, 75)
    assert assess(()).score is None
    assert assess((evaluate(MUST, (2,)),)).status == "eligible"
    with pytest.raises(ValueError, match=r"."):
        Rule(DAYS, "?", 2, "mandatory")


def test_frequency_rule_and_no_occurrences() -> None:
    rule = replace(MUST, metric=Metric(Measure(), Statistic(method="frequency")), target=50)
    assert evaluate(rule, (1, 3)).met
    assert evaluate(rule, ()).met is None
    assert evaluate(rule, (3, 3, None)).met is None


def test_competition_ranks_use_unrounded_values() -> None:

    assert _ranks([1, 1, 1.0001, 2], higher=False) == {1: 1, 1.0001: 3, 2: 4}


def test_relative_means_and_paired_wins() -> None:
    sun = Rule(DAYS, ">", 0, "high", comparison="means")
    rain = Rule(DAYS, "<", 0, "low", comparison="means")
    base = (55, 55, 55)
    sunshine = (65, 54, 54)
    rainfall = (54, 54, 65)
    assert evaluate(sun, sunshine, base).met
    assert not evaluate(rain, rainfall, base).met
    rain = replace(rain, comparison="wins")
    wins = evaluate(rain, rainfall, base)
    assert (wins.met, wins.hits) == (True, 2)
    assert assess((evaluate(sun, sunshine, base), wins)).score == pytest.approx(100)
    sun = replace(sun, comparison="wins")
    assert not evaluate(sun, sunshine, base).met
    assert not evaluate(replace(rain, frequency=70), rainfall, base).met
    gap = evaluate(rain, rainfall, (55, None, 55))
    assert (gap.met, gap.sample, gap.hits) == (None, 2, 1)
    assert gap.differences == (-1, None, 10)
    assert assess((gap, wins)).status == "eligible"
    assert assess((gap, wins)).score is None
    assert assess((evaluate(replace(rain, importance="mandatory"), rainfall, (55, None, 55)),)).status == "insufficient"
    assert evaluate(rain, (54, 55, 65), base).hits == 1
    disjoint = evaluate(sun, (None, 44, 55), (55, 55, None))
    assert (disjoint.sample, disjoint.met) == (1, None)
    assert evaluate(replace(rain, comparison="means"), (40,), (55,)).actual == pytest.approx(-15)
    assert evaluate(replace(rain, comparison="means"), (55,), (40,)).actual == pytest.approx(15)
