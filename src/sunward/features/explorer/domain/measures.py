"""Versioned daily inputs and aggregations for historical stays."""

from dataclasses import dataclass
from math import isfinite

FIELDS = {
    "fraction": "%",
    "sunshine": "h",
    "daylight": "h",
    "temperature": "°C",
    "low": "°C",
    "high": "°C",
    "rain": "mm",
}
OPERATORS = (">=", ">", "<=", "<", "=")


@dataclass(frozen=True, slots=True)
class Condition:
    """One same-day comparison in display units."""

    field: str
    operator: str
    threshold: float

    def __post_init__(self) -> None:
        if self.field not in FIELDS:
            msg = "Unknown daily field."
            raise ValueError(msg)
        if self.operator not in OPERATORS:
            msg = "Unknown comparison operator."
            raise ValueError(msg)
        if not isfinite(self.threshold):
            msg = "Enter a finite threshold."
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Definition:
    """The period operation is valid only when every required day is valid."""

    label: str
    unit: str
    aggregation: str
    inputs: tuple[str, ...]
    defaults: tuple[Condition, ...] = ()
    version: int = 1
    coverage: str = "all_days"


def _days(name: str, *rules: Condition) -> Definition:
    return Definition(name, "days", "count", tuple(r.field for r in rules), rules)


PLEASANT = (Condition("fraction", ">=", 50), Condition("rain", "<", 1))
WINTER = (*PLEASANT, Condition("high", ">=", 15))
GENERAL = (Condition("high", ">=", 18), Condition("high", "<=", 27))

DEFINITIONS = {
    "pleasant_winter_days": _days("Pleasant winter days", *WINTER),
    "pleasant_general_days": _days("Pleasant general days", *PLEASANT, *GENERAL),
    "sunshine_hours": Definition("Sunshine", "h", "sum", ("sunshine",)),
    "sun_fraction": Definition("Mean daily sunshine fraction", "%", "avg", ("fraction",)),
    "sunny_days": _days("Sunny days", Condition("fraction", ">=", 70)),
    "mostly_sunny_days": _days("Mostly sunny days", Condition("fraction", ">=", 50)),
    "gloomy_run": Definition("Longest gloomy spell", "days", "run", ("sunshine",), (Condition("sunshine", "<", 1),)),
    "gloomy_days": _days("Gloomy days", Condition("sunshine", "<", 1)),
    "mean_temperature_c": Definition("Mean temperature", "°C", "avg", ("temperature",)),
    "mean_low_c": Definition("Mean daily low", "°C", "avg", ("low",)),
    "mean_high_c": Definition("Mean daily high", "°C", "avg", ("high",)),
    "coldest": Definition("Lowest temperature", "°C", "min", ("low",)),
    "hottest": Definition("Highest temperature", "°C", "max", ("high",)),
    "temperature_days": _days("Days in temperature range", *GENERAL),
    "precipitation_mm": Definition("Precipitation", "mm", "sum", ("rain",)),
    "wet_days": _days("Wet days", Condition("rain", ">=", 1)),
    "dry_days": _days("Dry days", Condition("rain", "<", 1)),
    "combined_days": _days("All daily conditions", *WINTER),
}


@dataclass(frozen=True, slots=True)
class Measure:
    """An immutable measure with explicitly captured daily thresholds."""

    key: str = "pleasant_winter_days"
    conditions: tuple[Condition, ...] | None = None
    version: int = 1

    def __post_init__(self) -> None:
        if self.key not in DEFINITIONS or self.version != DEFINITIONS[self.key].version:
            msg = "Unknown measure or definition version."
            raise ValueError(msg)
        if self.conditions is None:
            object.__setattr__(self, "conditions", self.definition.defaults)
        elif (
            self.key != "combined_days"
            and tuple(c.field for c in self.conditions) != tuple(c.field for c in self.definition.defaults)
        ) or (self.key == "combined_days" and not self.conditions):
            msg = "Conditions do not match this measure."
            raise ValueError(msg)

    @property
    def definition(self) -> Definition:
        """Resolve the version checked at construction."""
        return DEFINITIONS[self.key]

    @property
    def inputs(self) -> tuple[str, ...]:
        """Custom conjunctions can have different daily inputs."""
        return tuple(c.field for c in self.conditions) if self.conditions else self.definition.inputs


@dataclass(frozen=True, slots=True)
class Reading:
    """One stay with independent day coverage for one measure."""

    value: float | None
    valid: int
    missing_dates: int
    missing_inputs: int
    zero_daylight: int
