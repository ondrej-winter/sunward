"""Generate inclusive UTC stays independently of available weather."""

from calendar import month_abbr, monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sunward.features.climate.domain import IFS_START, Period, parse_date

DECEMBER = 12


def last_day() -> date:
    """Return the last fully elapsed UTC day, without claiming archive availability."""
    return datetime.now(UTC).date() - timedelta(days=1)


@dataclass(frozen=True)
class Occurrences:
    """One alternative, with boundary failures visible separately from weather gaps."""

    label: str
    periods: tuple[Period, ...]
    skipped: tuple[int, ...] = ()
    fixed: bool = False

    @property
    def days(self) -> int:
        """Count expected UTC dates, including leap days."""
        return sum(period.days for period in self.periods)


@dataclass(frozen=True)
class Stay:
    """A fixed interval, recurring month/day range or selection of months."""

    months: tuple[int, ...] = (12,)
    continuous: bool = False
    start: str = ""
    end: str = ""
    fixed: bool = False

    def preview(self, first: int, last: int) -> tuple[Occurrences, ...]:
        """Resolve the same dates for display, analysis and import planning."""
        latest = last_day()
        if self.fixed:
            period = Period(parse_date(self.start), parse_date(self.end))
            if period.start < IFS_START or period.end > latest:
                msg = f"Choose dates from {IFS_START} through {latest}."
                raise ValueError(msg)
            return (Occurrences("Fixed stay", (period,), fixed=True),)
        if not IFS_START.year <= first <= last <= latest.year:
            msg = f"Choose a window within {IFS_START.year} to {latest.year}."
            raise ValueError(msg)
        window = Period(date(first, 1, 1), min(date(last, 12, 31), latest))
        if self.start or self.end:
            return (self._recurring(window),)
        months = sorted(set(self.months))
        if not months or months[0] < 1 or months[-1] > DECEMBER:
            msg = "Choose at least one valid month."
            raise ValueError(msg)
        if not self.continuous:
            return tuple(_months(window, m, m) for m in months)
        if len(months) == DECEMBER:
            return (_months(window, 1, DECEMBER),)
        starts = [m for m in months if ((m - 2) % DECEMBER) + 1 not in months]
        if len(starts) != 1:
            msg = "Choose consecutive months for one continuous stay."
            raise ValueError(msg)
        start = starts[0]
        return (_months(window, start, (start + len(months) - 2) % DECEMBER + 1),)

    def _recurring(self, window: Period) -> Occurrences:
        begin = parse_date(f"2000-{self.start}")
        final = parse_date(f"2000-{self.end}")
        periods = []
        skipped = []
        for year in range(window.start.year + int(begin > final), window.end.year + 1):
            try:
                start = begin.replace(year=year - int(begin > final))
                end = final.replace(year=year)
            except ValueError:
                skipped.append(year)
                continue
            if end <= window.end:
                periods.append(Period(start, end))
        return Occurrences(f"{self.start} to {self.end}", tuple(periods), tuple(skipped))


def _months(window: Period, start: int, end: int) -> Occurrences:
    label = month_abbr[start] if start == end else f"{month_abbr[start]} to {month_abbr[end]}"
    periods = []
    for year in range(window.start.year + int(start > end), window.end.year + 1):
        final = date(year, end, monthrange(year, end)[1])
        if final <= window.end:
            periods.append(Period(date(year - int(start > end), start, 1), final))
    return Occurrences(label, tuple(periods))
