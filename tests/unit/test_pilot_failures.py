import csv
import json
from datetime import date

import duckdb
import httpx
import pytest

from sunward.adapters.inbound.cli.__main__ import main
from sunward.features.climate.domain import observation
from tests.unit.test_archive_cli import mock_http, synthetic_reply

DECEMBER_DATES = ["2025-12-29", "2025-12-30", "2025-12-31"]
USAGE_ERROR_EXIT_CODE = 2


def run_cli(monkeypatch, *args: str) -> int:
    monkeypatch.setattr("sys.argv", ["sunward", *args])
    return main()


@pytest.mark.parametrize(
    ("response", "status"),
    [
        (None, "unreachable"),
        (httpx.Response(503), "http_error"),
        (httpx.Response(302, headers={"Location": "https://other.example"}), "http_error"),
        (httpx.Response(200, content=b"malformed JSON"), "invalid_response"),
        (httpx.Response(200, json=[]), "invalid_response"),
        (httpx.Response(200, json={"error": True, "reason": "Synthetic archive failure"}), "api_error"),
    ],
)
def test_diagnostic_reports_transport_http_and_api_failures(monkeypatch, capsys, response, status) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if response is None:
            msg = "Synthetic unavailable connection"
            raise httpx.ConnectError(msg, request=request)
        return response

    mock_http(monkeypatch, httpx.MockTransport(respond))
    assert run_cli(monkeypatch, "diagnose") == 1
    result = json.loads(capsys.readouterr().out)
    assert (result["status"], result["reachable"]) == (status, response is not None)


@pytest.mark.parametrize(
    ("overrides", "status"),
    [
        ({"utc_offset_seconds": 3600}, "invalid_response"),
        ({"daily": []}, "invalid_response"),
        ({"daily": {"time": "2025-12-29"}}, "invalid_response"),
        ({"daily_units": None}, "invalid_response"),
        ({"daily": None}, "incomplete_coverage"),
    ],
)
def test_diagnostic_validates_response_metadata(monkeypatch, capsys, overrides, status) -> None:
    reply = synthetic_reply(DECEMBER_DATES) | overrides
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=reply)))
    assert run_cli(monkeypatch, "diagnose") == 1
    result = json.loads(capsys.readouterr().out)
    assert (result["status"], result["reachable"]) == (status, True)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("unit", ("invalid_response", 0, 3, [])),
        ("length", ("invalid_response", 0, 3, [])),
        ("dates", ("invalid_response", 1, 0, DECEMBER_DATES[:2])),
        ("number", ("invalid_response", 1, 3, [])),
        ("gaps", ("incomplete_coverage", 2, 2, DECEMBER_DATES[2:])),
        ("field", ("incomplete_coverage", 0, 3, [])),
    ],
)
def test_diagnostic_counts_only_values_with_valid_dates_and_units(monkeypatch, capsys, case, expected) -> None:
    status, valid_high, valid_rain, missing_dates = expected
    reply = synthetic_reply(DECEMBER_DATES[:2] if case == "gaps" else DECEMBER_DATES)
    daily, units = reply["daily"], reply["daily_units"]
    assert isinstance(daily, dict)
    assert isinstance(units, dict)
    match case:
        case "unit":
            units["temperature_2m_max"] = "°F"
        case "length":
            daily["temperature_2m_max"] = [14]
        case "dates":
            daily["time"] = ["2025-12-31", "2025-12-29", "2025-12-29", False, "2025-13-01", "2025-11-28"]
            daily["temperature_2m_max"] = [17, 15, 16, 11, 12, 13]
        case "number":
            daily["temperature_2m_max"] = [True, "missing", 14]
        case "field":
            del daily["temperature_2m_max"]
            del units["temperature_2m_max"]
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=reply)))
    assert run_cli(monkeypatch, "diagnose") == 1
    result = json.loads(capsys.readouterr().out)
    assert (result["status"], result["reachable"]) == (status, True)
    assert result["coverage"]["temperature_2m_max"] == {"valid": valid_high, "expected": 3}
    assert result["coverage"]["precipitation_sum"] == {"valid": valid_rain, "expected": 3}
    assert result["missing_dates"] == missing_dates


@pytest.mark.parametrize("endpoint", ["", "ftp://example.com", "https://archive.example/v1/archive", "http://host:bad"])
def test_endpoint_is_required_and_only_accepts_a_base_url(monkeypatch, capsys, endpoint) -> None:
    monkeypatch.setenv("OPEN_METEO_BASE_URL", endpoint)
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "diagnose")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "OPEN_METEO_BASE_URL" in capsys.readouterr().err


@pytest.mark.parametrize(
    "contents",
    [
        None,
        "name,latitude,longitude\nSynthetic,15,12\n",
        "location_id,name,latitude,longitude\n",
        "location_id,name,latitude,longitude\na,Synthetic,15,12\na,Another,16,13\n",
        "location_id,name,latitude,longitude\n,Synthetic,15,12\n",
        "location_id,name,latitude,longitude\na,,15,12\n",
        "location_id,name,latitude,longitude\na,Synthetic,nan,12\n",
        "location_id,name,latitude,longitude\na,Synthetic,15,181\n",
        "location_id,name,latitude,longitude\na,Synthetic,15\n",
        "location_id,name,latitude,longitude\na,Synthetic,15,12,extra\n",
        'location_id,name,latitude,longitude\na,"unterminated',
    ],
)
def test_invalid_shortlists_fail_before_a_request(monkeypatch, tmp_path, contents) -> None:
    shortlist = tmp_path / "synthetic.csv"
    if contents is not None:
        shortlist.write_text(contents)

    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request to {request.url}")

    mock_http(monkeypatch, httpx.MockTransport(unexpected))
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import", str(shortlist), "--start", "2025-01-01", "--end", "2025-01-01")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


@pytest.mark.parametrize(
    ("start", "end"),
    [("2025-01-02", "2025-01-01"), ("2025-02-29", "2025-03-01"), ("20250101", "2025-01-01")],
)
def test_invalid_dates_fail_before_retrieval(monkeypatch, start, end) -> None:
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "diagnose", "--start", start, "--end", end)
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


@pytest.mark.parametrize("failure", ["interrupt", "transient", "permanent"])
def test_failed_import_keeps_previous_locations_and_resumes(monkeypatch, capsys, tmp_path, failure) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\nb,Synthetic B,42,7\n")
    cache = tmp_path / "cache"
    attempts = 0
    broken = True

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if broken and request.url.params["latitude"] == "42.0":
            attempts += 1
            if failure == "interrupt":
                raise KeyboardInterrupt
            return httpx.Response(503 if failure == "transient" else 404)
        return httpx.Response(200, json=synthetic_reply(DECEMBER_DATES))

    monkeypatch.setattr("sunward.features.climate.adapters.archive.sleep", lambda _: None)
    mock_http(monkeypatch, httpx.MockTransport(respond))
    args = (
        "import",
        str(shortlist),
        "--start",
        DECEMBER_DATES[0],
        "--end",
        DECEMBER_DATES[-1],
        "--cache-dir",
        str(cache),
    )
    if failure == "interrupt":
        with pytest.raises(KeyboardInterrupt):
            run_cli(monkeypatch, *args)
    else:
        assert run_cli(monkeypatch, *args) == 1
        report = json.loads(capsys.readouterr().out)
        assert report["rows_written"] == len(DECEMBER_DATES)
        assert report["disk_bytes"] > 0
        assert report["locations"][1]["missing_days"] == len(DECEMBER_DATES)
        assert report["locations"][1]["status"] == "http_error"
    assert attempts == {"interrupt": 1, "permanent": 1, "transient": 3}[failure]
    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        rows = database.execute("SELECT location_id, date, model FROM read_parquet(?) ORDER BY date", [str(parquet)])
        assert rows.fetchall() == [("a", date.fromisoformat(day), "era5") for day in DECEMBER_DATES]
    broken = False
    for _ in range(2):
        assert run_cli(monkeypatch, *args) == 0
    paths = [str(file) for file in cache.rglob("*.parquet")]
    with duckdb.connect() as database:
        rows = database.execute(
            "SELECT location_id, count(*), count(DISTINCT date) FROM read_parquet(?) GROUP BY location_id ORDER BY 1",
            [paths],
        )
        assert rows.fetchall() == [(key, len(DECEMBER_DATES), len(DECEMBER_DATES)) for key in ("a", "b")]


def test_import_retains_other_fields_and_skips_empty_payload(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\nb,Synthetic B,42,7\n")
    cache = tmp_path / "cache"

    def respond(request: httpx.Request) -> httpx.Response:
        reply = synthetic_reply(DECEMBER_DATES if request.url.params["latitude"] == "41.0" else [])
        units = reply["daily_units"]
        assert isinstance(units, dict)
        units["temperature_2m_max"] = "°F"
        return httpx.Response(200, json=reply)

    mock_http(monkeypatch, httpx.MockTransport(respond))
    assert (
        run_cli(
            monkeypatch,
            "import",
            str(shortlist),
            "--start",
            DECEMBER_DATES[0],
            "--end",
            DECEMBER_DATES[-1],
            "--cache-dir",
            str(cache),
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["rows_written"] == len(DECEMBER_DATES)
    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        result = database.execute(
            "SELECT DISTINCT location_id, temperature_2m_max, precipitation_sum FROM read_parquet(?)", [str(parquet)]
        )
        assert result.fetchall() == [("a", None, 1.0)]


def test_leap_month_metrics_cover_thresholds_zero_daylight_and_missing_dates(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\nsanremo,Synthetic Sanremo,43,7\n")
    cache = tmp_path / "cache"
    output = tmp_path / "synthetic-report.csv"
    dates = [f"2024-02-{day}" for day in range(23, 30)]
    payload = synthetic_reply(dates)
    payload["daily"] = {
        "time": dates,
        "sunshine_duration": [7000, 5000, 4999, 3600, 3599, 0, 5400],
        "daylight_duration": [10_000, 10_000, 10_000, 7200, 5140, 0, 8000],
        "temperature_2m_mean": [2, 4, 6, 8, 10, 12, None],
        "temperature_2m_min": [0, 2, 4, 6, 8, 10, 12],
        "temperature_2m_max": [15, 18, 27, 27, 27.01, 14.99, None],
        "precipitation_sum": [0.99, 0, 0, 0.99, 1, 1.01, 0],
    }
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))
    assert (
        run_cli(
            monkeypatch, "import", str(shortlist), "--start", dates[0], "--end", dates[-1], "--cache-dir", str(cache)
        )
        == 1
    )
    capsys.readouterr()
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    def read_report(*period: str) -> dict[str, str]:
        assert (
            run_cli(monkeypatch, "compare", str(shortlist), "--cache-dir", str(cache), "--csv", str(output), *period)
            == 0
        )
        console = capsys.readouterr().out
        with output.open() as handle:
            (result,) = list(csv.DictReader(handle))
        for key in ("sunshine_hours", "wet_days", "pleasant_winter_days"):
            if result[key]:
                assert result[key] in console
        return result

    report = read_report("--month", "2024-02")
    assert report["expected_days"] == "29"
    assert report["reference"] == "yes"
    assert report["sunshine_hours_valid_days"] == "7"
    assert report["missing_days"] == "22"
    assert report["zero_daylight_days"] == "1"
    assert report["missing_input_days"] == "1"
    assert report["mean_temperature_c"] == "7"
    assert report["mean_low_c"] == "6"
    assert report["mean_high_c"] == "21.5"
    assert [
        report[name]
        for name in (
            "sunny_days",
            "mostly_sunny_days",
            "gloomy_days",
            "wet_days",
            "pleasant_winter_days",
            "pleasant_general_days",
        )
    ] == ["2", "5", "2", "2", "3", "2"]
    assert report["sunny_days_valid_days"] == "6"
    assert report["sunny_days_status"] == "partial"
    assert report["rank"] == ""
    assert read_report("--year", "2024")["expected_days"] == "366"
    assert read_report("--month", "2024-02", "--sunny-fraction", "0.8")["sunny_days"] == "0"
    one_day = read_report("--start", dates[-1], "--end", dates[-1])
    assert one_day["sunshine_hours"] == "1.5"
    assert one_day["mean_high_c"] == ""
    assert one_day["mean_high_c_status"] == "unavailable"


@pytest.mark.parametrize(
    "options",
    [
        ("--start", "2024-01-01"),
        ("--year", "2024", "--end", "2024-01-01"),
        ("--year", "2024", "--sunny-fraction", "nan"),
        ("--year", "2024", "--sunny-fraction", "1.1"),
        ("--year", "2024", "--gloomy-seconds", "-1"),
        ("--year", "2024", "--general-min-c", "28"),
        ("--year", "2024", "--dataset", ""),
    ],
)
def test_invalid_comparison_settings(monkeypatch, tmp_path, options) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "compare", str(shortlist), *options)
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


def test_empty_cache_preserves_shortlist_and_ignores_network_configuration(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    monkeypatch.delenv("OPEN_METEO_BASE_URL", raising=False)
    assert (
        run_cli(monkeypatch, "compare", str(shortlist), "--year", "2024", "--cache-dir", str(tmp_path / "cache")) == 0
    )
    report = capsys.readouterr().out
    assert "Synthetic A" in report
    assert "Ranking coverage 0/366" in report
    assert "unavailable" in report


def test_oversized_numeric_value_is_unavailable() -> None:
    assert observation(10**400) is None
