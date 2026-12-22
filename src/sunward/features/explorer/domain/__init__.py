"""Immutable geography applied before grouping candidate cells."""

from dataclasses import dataclass

LATITUDE_LIMIT = 90
LONGITUDE_LIMIT = 180
DEFAULT_EXCLUSIONS = ("ES", "FR")


@dataclass(frozen=True, slots=True)
class Town:
    """One populated place, including the reason for an unusable assignment."""

    id: str
    name: str
    country: str
    cell: str
    latitude: float
    longitude: float
    feature: str
    distance: float | None
    status: str


@dataclass(frozen=True)
class Area:
    """A search-specific snapshot independent of the current map position."""

    excluded: tuple[str, ...] = DEFAULT_EXCLUSIONS
    countries: tuple[str, ...] = ()
    bounds: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if self.bounds:
            south, west, north, east = self.bounds
            if not (
                -LATITUDE_LIMIT <= south < north <= LATITUDE_LIMIT
                and -LONGITUDE_LIMIT <= west < east <= LONGITUDE_LIMIT
            ):
                msg = "Invalid geographic bounds."
                raise ValueError(msg)

    def contains(self, town: Town) -> bool:
        """Check country and point, independent of the native cell's centre."""
        if town.country in self.excluded or (self.countries and town.country not in self.countries):
            return False
        if not self.bounds:
            return True
        south, west, north, east = self.bounds
        return south <= town.latitude <= north and west <= town.longitude <= east
