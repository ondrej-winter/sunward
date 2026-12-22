from datetime import date

import pytest

from sunward.features.climate.domain import Period
from sunward.features.explorer.domain.calendar import Stay


@pytest.mark.parametrize(("first", "expected"), [(2017, 9), (2021, 5), (2025, 1)])
def test_complete_intervals(first, expected) -> None:
    months = Stay(months=(1, 12)).preview(first, 2025)
    assert [len(part.periods) for part in months] == [expected, expected]
    (winter,) = Stay(months=(1, 2, 12), continuous=True).preview(first, 2025)
    assert len(winter.periods) == expected - 1
    assert all(p.start.year + 1 == p.end.year for p in winter.periods)
    (stay,) = Stay(start="12-20", end="01-05").preview(first, 2025)
    assert [p.days for p in stay.periods] == [17] * (expected - 1)


def test_leap_and_fixed_dates() -> None:
    day = Period(date(2024, 2, 29), date(2024, 2, 29))
    (leap,) = Stay(start="02-29", end="02-29").preview(2017, 2025)
    assert leap.periods[-1] == day
    assert [p.end.year for p in leap.periods] == [2020, 2024]
    assert leap.skipped == (2017, 2018, 2019, 2021, 2022, 2023, 2025)
    (once,) = Stay(start="2024-02-29", end="2024-02-29", fixed=True).preview(2021, 2022)
    assert once.periods == (day,)
    assert once.fixed
    (span,) = Stay(start="02-28", end="03-01").preview(2023, 2024)
    assert [p.days for p in span.periods] == [2, 3]


@pytest.mark.parametrize(
    "stay",
    [
        Stay(months=()),
        Stay(months=(1, 13)),
        Stay(months=(1, 3), continuous=True),
        Stay(start="02-30", end="03-01"),
        Stay(start="02-01"),
        Stay(start="2021-01-02", end="2021-01-01", fixed=True),
        Stay(start="2016-01-01", end="2016-01-01", fixed=True),
    ],
)
def test_invalid_stays(stay) -> None:
    with pytest.raises(ValueError, match=r"."):
        stay.preview(2017, 2025)
