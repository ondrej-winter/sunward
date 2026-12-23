from sunward.features.explorer.domain.measures import Measure
from sunward.features.explorer.domain.scoring import Assessment, Rule, assess, choose, evaluate
from sunward.features.explorer.domain.statistics import Metric, Statistic

DAYS = Metric(Measure(), Statistic())


def month(high: int | None, low: int | None, *requirements: int | None) -> Assessment:
    clauses = [("high", high), ("low", low), *(("mandatory", m) for m in requirements)]
    return assess(tuple(evaluate(Rule(DAYS, ">", 0, w), (v,)) for w, v in clauses))


def test_select_complete_winners_only() -> None:
    perfect = month(1, 1, 1)
    good = month(1, 0, 1)
    zero = month(0, 0, 1)
    a = choose((perfect, zero))
    b = choose((good, good))
    assert (a.score, a.winners, a.passing) == (100, (0,), (0, 1))
    assert (b.score, b.winners, b.passing) == (75, (0, 1), (0, 1))
    unknown = month(None, None, None)
    a = choose((perfect, unknown))
    b = choose((good, unknown))
    assert (a.score, a.ties) == (100, (1,))
    assert (b.status, b.score, b.winners) == ("eligible", None, (0,))
    assert choose((good, month(1, 1, 0))).score == good.score
    assert choose((good, month(0, None, None))).score == good.score
    assert choose((month(1, None, 1),)).score is None
    assert choose((assess(()), assess(()))).winners == ()


def test_separate_requirements_do_not_pool() -> None:
    fail = month(1, 1, 1, 0)
    assert choose((fail, month(1, 1, 0, 1))).status == "near_miss"
    assert choose((fail, month(1, 1, None, 1))).status == "insufficient"
