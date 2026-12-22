from math import sqrt

import pytest

from sunward.features.explorer.domain.statistics import Method, Statistic, summarize


def test_reliability() -> None:
    years = (2021, 2022, 2023, 2024, 2025)
    counts = (0, 0, 2, 3, 5)
    expected: dict[Method, float] = {"mean": 2, "median": 2, "worst": 0, "best": 5, "percentile": 4.2, "frequency": 60}
    for method, number in expected.items():
        stats = summarize(years, counts, Statistic(method=method))
        assert stats.value == pytest.approx(number)
        assert stats.worst_years == (2021, 2022)
        assert stats.best_years == (2025,)
        assert stats.deviation == pytest.approx(sqrt(3.6))
    rain = summarize(years, counts, Statistic(method="best", higher=False))
    assert rain.best_years == (2021, 2022)
    partial = summarize(years, (None, *counts[1:]), Statistic(method="frequency"))
    assert (partial.hits, partial.size, partial.value) == (3, 4, 75)
    empty = summarize((), (), Statistic())
    assert empty.value is None
    assert empty.deviation is None
    with pytest.raises(ValueError, match=r"."):
        Statistic(percentile=101)
