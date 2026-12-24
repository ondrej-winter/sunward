"""Identify native cells using the pinned Open-Meteo grid implementations."""

from dataclasses import dataclass
from math import asin, cos, floor, radians, sin, sqrt
from struct import pack, unpack

from sunward.features.climate.domain import IFS_MODEL, MODEL, coordinate

_RESOLUTION = 0.25
_MIN_LATITUDE = -90
_MIN_LONGITUDE = -180
_LAST_COLUMN = 1439
_EARTH_RADIUS_KM = 6371.0088
_ANTIMERIDIAN = 180
_LONGITUDE_SPAN = 2 * _ANTIMERIDIAN
ERA5_GRID = "copernicus_era5"
IFS_GRID = "ecmwf_ifs:o1280"
_IFS_HEMISPHERE_ROWS = 1280


def _float32(value: float) -> float:
    return unpack("=f", pack("=f", value))[0]


def _index(value: float, origin: float) -> int:
    # Open-Meteo performs this calculation in Float and rounds positive half-cell ties up.
    offset = _float32(_float32(value) - origin)
    return floor(_float32(offset / _RESOLUTION) + 0.5)


_IFS_ROW_SPACING = _float32(180 / (2 * _IFS_HEMISPHERE_ROWS + 0.5))


def _validate_point(latitude: float, longitude: float) -> tuple[float, float]:
    lat, lon = coordinate(latitude, 90), coordinate(longitude, 180)
    if lat is None or lon is None:
        msg = "Invalid grid coordinate."
        raise ValueError(msg)
    return lat, lon


def _distance_km(point: tuple[float, float], centre: tuple[float, float]) -> float:
    lat, lon = map(radians, point)
    target_lat, target_lon = map(radians, centre)
    haversine = sin((target_lat - lat) / 2) ** 2 + cos(lat) * cos(target_lat) * sin((target_lon - lon) / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * asin(sqrt(min(1.0, haversine)))


@dataclass(frozen=True)
class Era5Cell:
    """A row and column of the native 0.25-degree ERA5 grid."""

    row: int
    column: int

    @classmethod
    def nearest(cls, latitude: float, longitude: float) -> "Era5Cell":
        """Resolve coordinates using the pinned RegularGrid rounding rule."""
        lat, lon = _validate_point(latitude, longitude)
        return cls(_index(lat, _MIN_LATITUDE), min(_index(lon, _MIN_LONGITUDE), _LAST_COLUMN))

    @property
    def cell_id(self) -> str:
        """Identify a cell independently of town labels and display coordinates."""
        return f"{ERA5_GRID}:{self.row}:{self.column}"

    @property
    def centre(self) -> tuple[float, float]:
        """Return the centre latitude and longitude of the cell."""
        return _MIN_LATITUDE + self.row * _RESOLUTION, _MIN_LONGITUDE + self.column * _RESOLUTION

    def distance_km(self, latitude: float, longitude: float) -> float:
        """Measure great-circle distance from a point to the cell centre."""
        return _distance_km((latitude, longitude), self.centre)

    def matches_centre(self, latitude: float, longitude: float) -> bool:
        """Check exact coordinates of the native centre."""
        return self.centre == (latitude, longitude)


def _ifs_column_spacing(row: int) -> tuple[int, float]:
    columns = 20 + 4 * min(row, 2 * _IFS_HEMISPHERE_ROWS - row - 1)
    return columns, _float32(_LONGITUDE_SPAN / columns)


def _ifs_latitude(row: int) -> float:
    return _float32(_float32((_IFS_HEMISPHERE_ROWS - row - 1) * _IFS_ROW_SPACING) + _IFS_ROW_SPACING / 2)


def _ifs_row_match(row: int, latitude: float, longitude: float) -> tuple[int, float]:
    columns, spacing = _ifs_column_spacing(row)
    position = _float32(longitude / spacing)
    column = floor(abs(position) + 0.5)
    column = -column if position < 0 else column
    dy = _float32(_ifs_latitude(row) - latitude)
    dx = _float32(_float32(column * spacing) - longitude)
    return column % columns, _float32(_float32(dy * dy) + _float32(dx * dx))


@dataclass(frozen=True)
class IfsCell:
    """A row and column of the ECMWF IFS O1280 native grid."""

    row: int
    column: int

    @classmethod
    def from_id(cls, key: str) -> "IfsCell":
        """Decode only canonical O1280 IDs within the native row and column limits."""
        if not isinstance(key, str):
            msg = "Expected an IFS cell ID."
            raise TypeError(msg)
        row, column = map(int, key.split(":")[-2:])
        if not 0 <= row < 2 * _IFS_HEMISPHERE_ROWS or not 0 <= column < _ifs_column_spacing(row)[0]:
            msg = "IFS cell outside the native grid."
            raise ValueError(msg)
        cell = cls(row, column)
        if cell.cell_id != key:
            msg = "Invalid IFS cell identity."
            raise ValueError(msg)
        return cell

    @classmethod
    def nearest(cls, latitude: float, longitude: float) -> "IfsCell":
        """Resolve the nearest of two latitude rows using Open-Meteo's Float arithmetic."""
        lat, lon = map(_float32, _validate_point(latitude, longitude))
        offset = _float32(_float32(lat - _IFS_ROW_SPACING / 2) / _IFS_ROW_SPACING)
        row = max(0, min(2 * _IFS_HEMISPHERE_ROWS - 2, int(_float32(_IFS_HEMISPHERE_ROWS - 1 - offset))))
        column, distance = _ifs_row_match(row, lat, lon)
        next_column, next_distance = _ifs_row_match(row + 1, lat, lon)
        return cls(row, column) if distance < next_distance else cls(row + 1, next_column)

    @property
    def cell_id(self) -> str:
        """Identify a native O1280 grid row and column."""
        return f"{IFS_GRID}:{self.row}:{self.column}"

    @property
    def centre(self) -> tuple[float, float]:
        """Return the centre coordinates computed by Open-Meteo."""
        _, spacing = _ifs_column_spacing(self.row)
        longitude = _float32(self.column * spacing)
        if longitude >= _ANTIMERIDIAN:
            longitude = _float32(longitude - _LONGITUDE_SPAN)
        return _ifs_latitude(self.row), longitude

    def distance_km(self, latitude: float, longitude: float) -> float:
        """Measure great-circle distance from a point to the native centre."""
        return _distance_km((latitude, longitude), self.centre)

    def matches_centre(self, latitude: float, longitude: float) -> bool:
        """Compare native coordinates at the archive's single-precision resolution."""
        return self.centre == (_float32(latitude), _float32(longitude))


def grid_cell_type(model: str) -> type[Era5Cell] | type[IfsCell]:
    """Select the native grid for the archive model."""
    if model == IFS_MODEL:
        return IfsCell
    if model == MODEL:
        return Era5Cell
    msg = f"No native grid is configured for model {model!r}."
    raise ValueError(msg)
