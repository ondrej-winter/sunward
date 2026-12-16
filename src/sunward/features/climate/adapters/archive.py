"""Request and validate daily ERA5 data from Open-Meteo."""

from __future__ import annotations

from collections import Counter
from os import getenv
from time import sleep
from typing import TYPE_CHECKING

import httpx

from sunward.features.climate.application import ArchiveError
from sunward.features.climate.domain import MODEL, UNITS, ArchiveResult, coordinate, observation, parse_date

if TYPE_CHECKING:
    from datetime import date

    from sunward.features.climate.domain import Location, Period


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
    if url.scheme not in {"http", "https"} or not url.host or url.userinfo or url.raw_path != b"/" or url.fragment:
        msg = "OPEN_METEO_BASE_URL must contain an HTTP(S) scheme, host and optional port."
        raise ValueError(msg)
    return url.copy_with(path="/v1/archive")


def fetch_archive(client: httpx.Client, endpoint: httpx.URL, location: Location, period: Period) -> ArchiveResult:
    """Fetch one location and retain observations with verifiable provenance."""
    try:
        response = client.get(
            endpoint,
            params={
                "latitude": location.latitude,
                "longitude": location.longitude,
                "models": MODEL,
                "timezone": "UTC",
                "elevation": "nan",
                "start_date": period.start.isoformat(),
                "end_date": period.end.isoformat(),
                "daily": ",".join(UNITS),
            },
        )
    except httpx.RequestError as exc:
        raise ArchiveError(str(exc), status="unreachable", retryable=True) from exc
    if not response.is_success:
        msg = f"HTTP {response.status_code}"
        raise ArchiveError(
            msg,
            status="http_error",
            http_status=response.status_code,
            retryable=response.status_code == 429 or response.status_code >= 500,  # noqa: PLR2004
        )
    try:
        payload = response.json()
    except ValueError as exc:
        msg = "The archive response is not valid JSON."
        raise ArchiveError(msg, status="invalid_response", http_status=response.status_code) from exc
    return _decode(payload, period, response.status_code)


def _decode(payload: object, period: Period, status: int) -> ArchiveResult:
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
    return ArchiveResult(
        (latitude, longitude),
        dates,
        units,
        rows,
        [day for day in period.dates() if day not in rows],
        issues,
        period.days,
    )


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


def fetch_with_retries(client: httpx.Client, endpoint: httpx.URL, location: Location, period: Period) -> ArchiveResult:
    """Retry transient failures twice before leaving the location pending."""
    for delay in (0.25, 0.5):
        try:
            return fetch_archive(client, endpoint, location, period)
        except ArchiveError as exc:
            if not exc.retryable:
                raise
            sleep(delay)
    return fetch_archive(client, endpoint, location, period)
