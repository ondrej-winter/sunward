"""Request and validate archived weather from Open-Meteo."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from math import isfinite
from os import getenv
from time import perf_counter, sleep
from typing import TYPE_CHECKING

import httpx

from sunward.diagnostics import current
from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import IFS_MODEL, MODEL, UNITS, ArchiveResult, coordinate, observation, parse_date
from sunward.features.climate.grid import grid_cell_type

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from datetime import date

    from sunward.features.climate.domain import Location, Period


_EXTREMA = ("temperature_2m_min", "temperature_2m_max")
_HOURS_PER_DAY = 24
RETRY_DELAYS = (0.25, 0.5)


def endpoint_url() -> httpx.URL:
    """Read the required base URL and append the archive path."""
    value = getenv("OPEN_METEO_BASE_URL", "").strip()
    if not value:
        msg = "Set OPEN_METEO_BASE_URL to configure the archive endpoint."
        raise ValueError(msg)
    try:
        url = httpx.URL(value)
    except httpx.InvalidURL as exc:
        msg = "OPEN_METEO_BASE_URL is not a valid URL."
        raise ValueError(msg) from exc
    if url.port is not None and not 1 <= url.port <= 65535:  # noqa: PLR2004 - TCP port range
        msg = "OPEN_METEO_BASE_URL must use a port from 1 through 65535."
        raise ValueError(msg)
    if url.scheme not in {"http", "https"} or not url.host or url.userinfo or url.raw_path != b"/" or url.fragment:
        msg = "OPEN_METEO_BASE_URL must contain an HTTP(S) scheme, host and optional port."
        raise ValueError(msg)
    return url.copy_with(path="/v1/archive")


def fetch_archive(
    client: httpx.Client, endpoint: httpx.URL, location: Location, period: Period, *, model: str = MODEL
) -> ArchiveResult:
    """Fetch one location and retain observations with verifiable provenance."""
    payload, status = _request(
        client,
        endpoint,
        period,
        {"latitude": str(location.latitude), "longitude": str(location.longitude), "elevation": "nan"},
        model=model,
    )
    return decode_archive(payload, period, status, hourly_extrema=model == IFS_MODEL)


def fetch_grid_tile(
    client: httpx.Client, endpoint: httpx.URL, locations: tuple[Location, ...], period: Period, *, model: str = MODEL
) -> dict[tuple[float, float], ArchiveResult]:
    """Fetch native centres and verify the complete set of returned cell identities."""
    payload, status = _request(client, endpoint, period, _grid_selection(locations), model=model)
    return _decode_tile(payload, status, locations, period, model)


async def fetch_grid_tile_async(
    client: httpx.AsyncClient, endpoint: httpx.URL, locations: tuple[Location, ...], period: Period, *, model: str
) -> dict[tuple[float, float], ArchiveResult]:
    """Fetch one tile with the same request and validation as the synchronous importer."""
    params = _parameters(period, _grid_selection(locations), model)
    with _attempt():
        response = await client.get(endpoint, params=params)
    payload, status = _response(response)
    return _decode_tile(payload, status, locations, period, model)


def _grid_selection(locations: tuple[Location, ...]) -> dict[str, str]:
    return {
        "latitude": ",".join(str(location.latitude) for location in locations),
        "longitude": ",".join(str(location.longitude) for location in locations),
        "elevation": ",".join(["nan"] * len(locations)),
        "cell_selection": "nearest",
    }


def _decode_tile(
    payload: object, status: int, locations: tuple[Location, ...], period: Period, model: str
) -> dict[tuple[float, float], ArchiveResult]:
    if isinstance(payload, dict) and (len(locations) == 1 or payload.get("error") is True):
        payload = [payload]
    if not isinstance(payload, list):
        msg = "Expected an archive response for each requested cell."
        raise ArchiveError(msg, status="invalid_response", http_status=status)
    results = [decode_archive(item, period, status, hourly_extrema=model == IFS_MODEL) for item in payload]
    cell_type = grid_cell_type(model)
    expected = {location.location_id: (location.latitude, location.longitude) for location in locations}
    by_id = {}
    for result in results:
        cell = cell_type.nearest(*result.coordinates)
        if cell.matches_centre(*result.coordinates):
            by_id[cell.cell_id] = replace(result, coordinates=cell.centre)
    if by_id.keys() != expected.keys() or len(results) != len(expected):
        msg = "The archive returned missing, unexpected or duplicate grid coordinates."
        raise ArchiveError(msg, status="invalid_response", http_status=status)
    return {coordinates: by_id[cell_id] for cell_id, coordinates in expected.items()}


def _json_float(token: str) -> float | str:
    # Preserve invalid tokens as evidence without emitting non-JSON numbers
    # in diagnostic output or stored units. Observation parsing rejects strings.
    value = float(token)
    return value if isfinite(value) else token


def _request(
    client: httpx.Client, endpoint: httpx.URL, period: Period, selection: dict[str, str], *, model: str = MODEL
) -> tuple[object, int]:
    params = _parameters(period, selection, model)
    with _attempt():
        response = client.get(endpoint, params=params)
    return _response(response)


def _parameters(period: Period, selection: dict[str, str], model: str) -> dict[str, str]:
    weather = {"daily": ",".join(UNITS)}
    if model == IFS_MODEL:
        weather = {"daily": ",".join(field for field in UNITS if field not in _EXTREMA), "hourly": "temperature_2m"}
    return {
        **selection,
        "models": model,
        "timezone": "UTC",
        "start_date": period.start.isoformat(),
        "end_date": period.end.isoformat(),
        **weather,
    }


@contextmanager
def _attempt() -> Generator[None]:
    event = current()
    started = perf_counter()
    if event:
        event.attempts += 1
    try:
        yield
    except httpx.RequestError as exc:
        if event:
            if isinstance(exc, httpx.TimeoutException):
                event.timeouts += 1
            else:
                event.transport_errors += 1
        raise ArchiveError(str(exc), status="unreachable", retryable=True) from exc
    finally:
        if event:
            event.archive_ms += (perf_counter() - started) * 1000


def _response(response: httpx.Response) -> tuple[object, int]:
    event = current()
    if not response.is_success:
        if event:
            event.http_errors += 1
        msg = f"HTTP {response.status_code}"
        raise ArchiveError(
            msg,
            status="http_error",
            http_status=response.status_code,
            retryable=response.status_code == 429 or response.status_code >= 500,  # noqa: PLR2004
        )
    try:
        return response.json(parse_constant=str, parse_float=_json_float), response.status_code
    except ValueError as exc:
        msg = "The archive response is not valid JSON."
        raise ArchiveError(msg, status="invalid_response", http_status=response.status_code) from exc


def decode_archive(payload: object, period: Period, status: int, *, hourly_extrema: bool = False) -> ArchiveResult:
    """Apply the daily archive contract to one returned location."""
    if not isinstance(payload, dict):
        msg = "Expected an archive JSON object."
        raise ArchiveError(msg, status="invalid_response", http_status=status)
    if payload.get("error") is True:
        raise ArchiveError(str(payload.get("reason", "Archive API error.")), status="api_error", http_status=status)

    latitude = coordinate(payload.get("latitude"), 90)
    longitude = coordinate(payload.get("longitude"), 180)
    if latitude is None or longitude is None or observation(payload.get("utc_offset_seconds")) != 0:
        msg = "The archive returned invalid coordinates or a non-UTC day basis."
        raise ArchiveError(msg, status="invalid_response", http_status=status)

    daily, dates = _daily_object(payload.get("daily"), status)
    units = payload.get("daily_units")
    issues: list[str] = []
    if not isinstance(units, dict):
        issues.append("The archive daily unit metadata is unavailable.")
        units = {}
    positions = _date_positions(dates, period, issues)
    rows: dict[date, dict[str, float | None]] = {day: {} for day in positions}
    for field in UNITS:
        values = _field_values(field, daily.get(field), units.get(field), len(dates), issues)
        for day, index in positions.items():
            value = values[index] if values is not None else None
            number = observation(value)
            if value is not None and number is None:
                issue = f"{field}: contains a value that is not a finite number."
                if issue not in issues:
                    issues.append(issue)
            rows[day][field] = number
    if hourly_extrema:
        _apply_extrema(rows, _hourly_extrema(payload, period, issues))
        units = units | {field: UNITS[field] for field in _EXTREMA}
    return ArchiveResult(
        (latitude, longitude),
        dates,
        units,
        rows,
        [day for day in period.dates() if day not in rows],
        issues,
        period.days,
    )


def _hourly_extrema(payload: dict[str, object], period: Period, issues: list[str]) -> dict[date, tuple[float, float]]:
    units = payload.get("hourly_units")
    if not isinstance(units, dict) or units.get("temperature_2m") != "°C":
        issues.append("Expected hourly temperature_2m in °C for the IFS daily extrema.")
        return {}
    hourly = payload.get("hourly")
    temperatures = hourly.get("temperature_2m") if isinstance(hourly, dict) else None
    times = hourly.get("time") if isinstance(hourly, dict) else None
    if not isinstance(temperatures, list) or not isinstance(times, list) or len(temperatures) != len(times):
        issues.append("IFS hourly temperatures do not align with the requested UTC hours.")
        return {}
    values = [observation(value) for value in temperatures]
    if any(value is None and raw is not None for value, raw in zip(values, temperatures, strict=True)):
        issues.append("IFS hourly temperatures contain a value that is not a finite number.")
    days = period.dates()
    expected = [f"{day.isoformat()}T{hour:02}:00" for day in days for hour in range(_HOURS_PER_DAY)]
    if times != expected:
        issues.append("IFS hourly temperatures do not align with the requested UTC hours.")
        by_hour: dict[str, float | None] = {}
        for timestamp, value in zip(times, values, strict=True):
            if isinstance(timestamp, str):
                by_hour[timestamp] = None if timestamp in by_hour else value
        values = [by_hour.get(timestamp) for timestamp in expected]
    extrema = {}
    for day, offset in zip(days, range(0, len(values), _HOURS_PER_DAY), strict=True):
        finite = [value for value in values[offset : offset + _HOURS_PER_DAY] if value is not None]
        if len(finite) == _HOURS_PER_DAY:
            extrema[day] = (min(finite), max(finite))
    return extrema


def _apply_extrema(rows: dict[date, dict[str, float | None]], extrema: dict[date, tuple[float, float]]) -> None:
    low, high = _EXTREMA
    for day, daily in rows.items():
        daily[low], daily[high] = extrema.get(day, (None, None))


def _daily_object(value: object, status: int) -> tuple[dict[str, object], list[object]]:
    daily = {} if value is None else value
    dates = daily.get("time", []) if isinstance(daily, dict) else None
    if not isinstance(daily, dict) or not isinstance(dates, list):
        msg = "The archive daily data or time array is invalid."
        raise ArchiveError(msg, status="invalid_response", http_status=status)
    return daily, dates


def _field_values(
    field: str, values: object, received_unit: object, count: int, issues: list[str]
) -> list[object] | None:
    unit = UNITS[field]
    if (values is not None or received_unit is not None) and received_unit != unit:
        issues.append(f"{field}: expected unit {unit!r}, received {received_unit!r}.")
        return None
    if values is None:
        return None
    if not isinstance(values, list) or len(values) != count:
        issues.append(f"{field}: values do not align with the returned dates.")
        return None
    return values


def _date_positions(values: list[object], period: Period, issues: list[str]) -> dict[date, int]:
    indexed = []
    for index, value in enumerate(values):
        try:
            day = parse_date(value) if isinstance(value, str) else None
        except ValueError:
            day = None
        if day is None:
            issues.append("The archive returned an invalid date.")
            continue
        if not period.start <= day <= period.end:
            issues.append(f"The archive returned an out-of-range date: {day}.")
            continue
        indexed.append((day, index))
    counts = Counter(day for day, _ in indexed)
    if len(counts) != len(indexed) or list(counts) != sorted(counts):
        issues.append("The archive dates contain duplicates or are out of order.")
    return {day: index for day, index in indexed if counts[day] == 1}


def fetch_with_retries(
    client: httpx.Client, endpoint: httpx.URL, location: Location, period: Period, *, model: str = MODEL
) -> ArchiveResult:
    """Retry transient failures twice before leaving the location pending."""
    return _retry_transient(partial(fetch_archive, client, endpoint, location, period, model=model))


def fetch_grid_tile_with_retries(
    client: httpx.Client, endpoint: httpx.URL, locations: tuple[Location, ...], period: Period, *, model: str = MODEL
) -> dict[tuple[float, float], ArchiveResult]:
    """Retry transient tile failures twice before leaving the tile pending."""
    return _retry_transient(partial(fetch_grid_tile, client, endpoint, locations, period, model=model))


def _retry_transient[T](fetch: Callable[[], T]) -> T:
    for delay in RETRY_DELAYS:
        try:
            return fetch()
        except ArchiveError as exc:
            if not exc.retryable:
                raise
            sleep(delay)
            if event := current():
                event.retries += 1
    return fetch()
