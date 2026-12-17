"""Define locations, UTC periods, and usable daily observations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite

UNITS = {
    "sunshine_duration": "s",
    "daylight_duration": "s",
    "temperature_2m_mean": "°C",
    "temperature_2m_min": "°C",
    "temperature_2m_max": "°C",
    "precipitation_sum": "mm",
}
MODEL = "era5"
IFS_MODEL = "ecmwf_ifs"
IFS_START = date(2017, 1, 1)


def parse_date(value: str) -> date:
    """Parse an ISO calendar date."""
    try:
        result = date.fromisoformat(value)
    except ValueError:
        result = None
    if result is None or value != result.isoformat():
        msg = f"Expected a YYYY-MM-DD date, got {value!r}."
        raise ValueError(msg)
    return result


@dataclass(frozen=True)
class Period:
    """An inclusive range of UTC calendar days."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            msg = "The end date must be on or after the start date."
            raise ValueError(msg)

    @property
    def days(self) -> int:
        """Count every date in the period."""
        return (self.end - self.start).days + 1

    def dates(self) -> list[date]:
        """Enumerate the requested dates in order."""
        return [self.start + timedelta(days=index) for index in range(self.days)]


def coordinate(value: object, limit: int) -> float | None:
    """Return a finite coordinate in range."""
    number = observation(value)
    return number if number is not None and abs(number) <= limit else None


def observation(value: object) -> float | None:
    """Return a finite JSON number suitable for storage."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if isfinite(number) else None


@dataclass(frozen=True)
class Location:
    """A stable shortlist identity and requested coordinates."""

    location_id: str
    name: str
    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        if not self.location_id.strip() or not self.name.strip():
            msg = "Location ID and name must be nonempty."
            raise ValueError(msg)
        if coordinate(self.latitude, 90) is None or coordinate(self.longitude, 180) is None:
            msg = f"Coordinates are invalid for {self.location_id!r}."
            raise ValueError(msg)


SANREMO = Location("sanremo", "Sanremo", 43.81725, 7.77720)


@dataclass(frozen=True)
class ArchiveResult:
    """Usable values and coverage evidence from one archive request."""

    coordinates: tuple[float, float]
    returned_dates: list[object]
    units: dict[str, object]
    rows: dict[date, dict[str, float | None]]
    missing_dates: list[date]
    issues: list[str]
    expected: int

    def coverage(self) -> dict[str, dict[str, int]]:
        """Count valid observations separately for every daily field."""
        return {
            field: {"valid": sum(values[field] is not None for values in self.rows.values()), "expected": self.expected}
            for field in UNITS
        }

    @property
    def status(self) -> str:
        """Classify the response contract and coverage."""
        if self.issues:
            return "invalid_response"
        if self.missing_dates or any(item["valid"] < self.expected for item in self.coverage().values()):
            return "incomplete_coverage"
        return "complete"


@dataclass(frozen=True)
class Thresholds:
    """Thresholds applied to unrounded daily observations."""

    sunny_fraction: float = 0.7
    mostly_sunny_fraction: float = 0.5
    gloomy_seconds: float = 3600.0
    wet_mm: float = 1.0
    pleasant_fraction: float = 0.5
    pleasant_rain_mm: float = 1.0
    winter_min_c: float = 15.0
    general_min_c: float = 18.0
    general_max_c: float = 27.0

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in self.__dict__.values()):
            msg = "Thresholds must be finite."
            raise ValueError(msg)
        if not all(
            0 <= value <= 1 for value in (self.sunny_fraction, self.mostly_sunny_fraction, self.pleasant_fraction)
        ):
            msg = "Sunshine fractions must be between zero and one."
            raise ValueError(msg)
        if min(self.gloomy_seconds, self.wet_mm, self.pleasant_rain_mm) < 0:
            msg = "Sunshine duration and precipitation thresholds must be nonnegative."
            raise ValueError(msg)
        if self.general_min_c > self.general_max_c:
            msg = "The general pleasant-day minimum must be at or below its maximum."
            raise ValueError(msg)


@dataclass(frozen=True)
class Metric:
    """A metric and the number of dates with all its required inputs."""

    value: int | float | None = None
    valid_days: int = 0

    def status(self, expected: int) -> str:
        """Distinguish unavailable, partial and complete results."""
        if self.valid_days == 0:
            return "unavailable"
        return "partial" if self.valid_days < expected else "complete"


@dataclass
class ComparisonRow:
    """A location's metrics, coverage, provenance and ranking."""

    location: Location
    metrics: dict[str, Metric]
    missing_days: int
    missing_input_days: int
    zero_daylight_days: int
    grid_cells: list[tuple[float, float]]
    shared_grid: bool
    archive_sources: list[str]
    rank: int | None = None
