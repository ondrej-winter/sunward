import csv
import json
from datetime import date, timedelta
from pathlib import Path

import duckdb
import httpx
import pytest

from sunward.adapters.inbound.cli.__main__ import main
from sunward.features.climate.adapters.cache import ParquetCache
from sunward.features.climate.domain import observation
from tests.unit.test_archive_cli import mock_http, synthetic_reply

PILOT = str(Path(__file__).resolve().parents[2] / "examples/pilot.csv")
DECEMBER_DATES = ["2025-12-29", "2025-12-30", "2025-12-31"]
USAGE_ERROR_EXIT_CODE = 2


def unexpected_request(request: httpx.Request) -> httpx.Response:
    pytest.fail(f"Unexpected request to {request.url}")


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


@pytest.mark.parametrize(
    "endpoint",
    [
        "",
        "ftp://example.com",
        "https://archive.example/v1/archive",
        "http://host:bad",
        "https://host:65536",
        "http://host:0",
    ],
)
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

    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import", str(shortlist), "--start", "2025-01-01", "--end", "2025-01-01")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


@pytest.mark.parametrize(
    ("start", "end"),
    [("2025-01-02", "2025-01-01"), ("2025-02-29", "2025-03-01"), ("20250101", "2025-01-01")],
)
@pytest.mark.parametrize("command", ["diagnose", "import"])
def test_invalid_dates_fail_before_retrieval(monkeypatch, tmp_path, start, end, command) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    args = [str(shortlist)] if command == "import" else []
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, command, *args, "--start", start, "--end", end)
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


def test_import_requires_configured_endpoint(monkeypatch, tmp_path, capsys) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import", str(shortlist), "--start", "2025-01-01", "--end", "2025-01-01")

    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "OPEN_METEO_BASE_URL" in capsys.readouterr().err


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
        assert report["elapsed_seconds"] >= 0
        assert report["locations"][1]["missing_days"] == len(DECEMBER_DATES)
        assert report["locations"][1]["status"] == "http_error"
    assert attempts == {"interrupt": 1, "permanent": 1, "transient": 3}[failure]
    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        rows = database.execute("SELECT location_id, date, model FROM read_parquet(?) ORDER BY date", [str(parquet)])
        assert rows.fetchall() == [("a", date.fromisoformat(day), "era5") for day in DECEMBER_DATES]

    def compare_cached(cache_dir):
        output = cache_dir / "report.csv"
        with monkeypatch.context() as offline:
            mock_http(offline, httpx.MockTransport(unexpected_request))
            offline.delenv("OPEN_METEO_BASE_URL")
            assert run_cli(offline, "compare", *args[1:-1], str(cache_dir), "--csv", str(output)) == 0
        return capsys.readouterr().out, output.read_text()

    partial_console, _ = compare_cached(cache)
    assert "Synthetic A" in partial_console
    assert "Ranking coverage 0/3" in partial_console
    broken = False
    results = []
    for location_cache in (cache, cache, tmp_path / "clean"):
        assert run_cli(monkeypatch, *args[:-1], str(location_cache)) == 0
        capsys.readouterr()
        results.append(compare_cached(location_cache))
    assert results[0] == results[1] == results[2]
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


def test_incomplete_overlap_preserves_validated_values_and_units(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    cache = tmp_path / "cache"
    dates = DECEMBER_DATES[:2]
    reply = synthetic_reply(dates[:1])
    daily = reply["daily"]
    assert isinstance(daily, dict)
    daily["precipitation_sum"] = [0]
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=reply)))

    def import_through(end: str, expected_exit: int) -> dict:
        assert (
            run_cli(monkeypatch, "import", str(shortlist), "--start", dates[0], "--end", end, "--cache-dir", str(cache))
            == expected_exit
        )
        return json.loads(capsys.readouterr().out)

    import_through(dates[0], 0)
    reply = synthetic_reply(dates)
    daily, units = reply["daily"], reply["daily_units"]
    assert isinstance(daily, dict)
    assert isinstance(units, dict)
    daily.update(precipitation_sum=[None, 0], temperature_2m_max=[75, 76], temperature_2m_min=[-1, -3])
    units["temperature_2m_max"] = "°F"
    summary = import_through(dates[-1], 1)
    (location,) = summary["locations"]
    assert (location["status"], len(location["issues"])) == ("invalid_response", 1)
    assert location["coverage"]["precipitation_sum"] == {"valid": 1, "expected": 2}
    assert location["coverage"]["temperature_2m_max"] == {"valid": 0, "expected": 2}

    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        rows = database.execute(
            """SELECT precipitation_sum, temperature_2m_min, temperature_2m_max, units->>'temperature_2m_max',
                      source, model, utc_offset_seconds, requested_latitude, requested_longitude,
                      returned_latitude, returned_longitude
               FROM read_parquet(?) ORDER BY date""",
            [str(parquet)],
        ).fetchall()
    provenance = ("https://archive.example/v1/archive", "era5", 0, 41.0, 7.0, 43.75, 7.75)
    assert rows == [(0, -1, 1, "°C", *provenance), (0, -3, None, "°F", *provenance)]

    for start, expected_high, expected_status in [(dates[0], "1", "partial"), (dates[-1], "", "unavailable")]:
        output = tmp_path / "synthetic.csv.out"
        with monkeypatch.context() as offline:
            mock_http(offline, httpx.MockTransport(unexpected_request))
            offline.delenv("OPEN_METEO_BASE_URL")
            assert (
                run_cli(
                    offline,
                    "compare",
                    str(shortlist),
                    "--start",
                    start,
                    "--end",
                    dates[-1],
                    "--cache-dir",
                    str(cache),
                    "--csv",
                    str(output),
                )
                == 0
            )
        capsys.readouterr()
        with output.open() as handle:
            (row,) = list(csv.DictReader(handle))
        assert row["mean_high_c"] == expected_high
        assert row["mean_high_c_status"] == expected_status
        assert row["wet_days_valid_days"] == row["expected_days"]

    reply = synthetic_reply(dates)
    daily = reply["daily"]
    assert isinstance(daily, dict)
    daily["temperature_2m_max"] = [15, 16]
    assert import_through(dates[-1], 0)["rows_written"] == len(dates)
    with duckdb.connect() as database:
        query = "SELECT * EXCLUDE (units), units->>'temperature_2m_max' FROM read_parquet(?) ORDER BY date"
        first = database.execute(query, [str(parquet)]).fetchall()
        assert [row[-3:] for row in first] == [(15, 1, "°C"), (16, 1, "°C")]
        assert import_through(dates[-1], 0)["rows_written"] == len(dates)
        assert database.execute(query, [str(parquet)]).fetchall() == first


@pytest.mark.parametrize("changed", ["endpoint", "requested cell", "returned cell"])
def test_conflicting_overlap_keeps_published_location(monkeypatch, capsys, tmp_path, changed) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    cache = tmp_path / "cache"
    dates = DECEMBER_DATES[:1]
    reply = synthetic_reply(dates)
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=reply)))
    args = ("import", str(shortlist), "--start", dates[0], "--cache-dir", str(cache), "--end")
    assert run_cli(monkeypatch, *args, dates[0]) == 0
    capsys.readouterr()
    (parquet,) = cache.rglob("*.parquet")
    first = parquet.read_bytes()

    reply = synthetic_reply(DECEMBER_DATES)
    match changed:
        case "endpoint":
            monkeypatch.setenv("OPEN_METEO_BASE_URL", "https://second-archive.example")
        case "requested cell":
            shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,8\n")
        case "returned cell":
            reply["longitude"] = 8.0
    assert run_cli(monkeypatch, *args, DECEMBER_DATES[-1]) == 1
    summary = json.loads(capsys.readouterr().out)
    (location,) = summary["locations"]
    assert summary["rows_written"] == 0
    assert location["status"] == "provenance_conflict"
    assert location["coverage"]["sunshine_duration"] == {"valid": 3, "expected": 3}
    assert "--dataset" in location["reason"]
    assert parquet.read_bytes() == first

    assert run_cli(monkeypatch, "import", str(shortlist), "--dataset", "second", *args[2:], DECEMBER_DATES[-1]) == 0
    expected_files = 2
    assert len(list(cache.rglob("*.parquet"))) == expected_files
    assert parquet.read_bytes() == first


def test_synthetic_history_overlap_across_new_year_and_leap_day(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\nsanremo,Synthetic Sanremo,43,7\n")
    start, seam, end = "2023-12-31", "2024-02-29", "2024-03-01"

    def respond(request: httpx.Request) -> httpx.Response:
        first = date.fromisoformat(request.url.params["start_date"])
        last = date.fromisoformat(request.url.params["end_date"])
        dates = [(first + timedelta(days=index)).isoformat() for index in range((last - first).days + 1)]
        payload = synthetic_reply(dates)
        daily = payload["daily"]
        assert isinstance(daily, dict)
        daily["sunshine_duration"] = [5400 if day == seam else 3600 for day in dates]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(respond))
    args = (str(shortlist), "--dataset", "synthetic-history")
    overlapping, clean = tmp_path / "overlapping", tmp_path / "clean"
    for cache, first, last in ((overlapping, start, seam), (overlapping, seam, end), (clean, start, end)):
        assert run_cli(monkeypatch, "import", *args, "--cache-dir", str(cache), "--start", first, "--end", last) == 0
    capsys.readouterr()

    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")
    results = []
    for cache in (overlapping, clean):
        (parquet,) = cache.rglob("*.parquet")
        with duckdb.connect() as database:
            dates = database.execute("SELECT date::VARCHAR FROM read_parquet(?) ORDER BY date", [str(parquet)])
            expected_days = 62
            keys = [row[0] for row in dates.fetchall()]
            assert len(keys) == len(set(keys)) == expected_days
            assert (keys[0], keys[1], keys[-2], keys[-1]) == (start, "2024-01-01", seam, end)
        output = cache / "synthetic-report.csv"
        assert (
            run_cli(
                monkeypatch,
                "compare",
                *args,
                "--cache-dir",
                str(cache),
                "--start",
                start,
                "--end",
                end,
                "--csv",
                str(output),
            )
            == 0
        )
        results.append((capsys.readouterr().out, output.read_text()))
        with output.open() as handle:
            (row,) = list(csv.DictReader(handle))
        assert row["sunshine_hours"] == "62.5"
        assert row["sunshine_hours_valid_days"] == row["expected_days"] == str(expected_days)
    assert results[0] == results[1]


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
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    def read_report(*period: str) -> dict[str, str]:
        assert (
            run_cli(monkeypatch, "compare", str(shortlist), "--cache-dir", str(cache), "--csv", str(output), *period)
            == 0
        )
        console = capsys.readouterr().out
        with output.open() as handle:
            (result,) = list(csv.DictReader(handle))
        assert "Synthetic Sanremo  sanremo  yes" in console
        assert f"{result['start_date']} through {result['end_date']} UTC" in console
        assert f"sunny_fraction={float(result['sunny_fraction']):g}" in console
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
    zero_daylight = read_report("--start", dates[-2], "--end", dates[-2])
    assert zero_daylight["sunshine_hours"] == "0"
    assert zero_daylight["sunshine_hours_valid_days"] == "1"
    assert zero_daylight["gloomy_days"] == "1"
    assert zero_daylight["zero_daylight_days"] == "1"
    assert zero_daylight["missing_input_days"] == "0"
    for metric in ("sunny_days", "mostly_sunny_days", "pleasant_winter_days", "pleasant_general_days"):
        assert zero_daylight[metric] == ""
        assert zero_daylight[f"{metric}_status"] == "unavailable"


@pytest.mark.parametrize(
    ("field", "samples", "counts"),
    [
        ("sunshine_duration", [6999, 7000, 7001], {"sunny_days": [0, 1, 1], "mostly_sunny_days": [1, 1, 1]}),
        (
            "sunshine_duration",
            [4999, 5000, 5001],
            {"mostly_sunny_days": [0, 1, 1], "pleasant_winter_days": [0, 1, 1], "pleasant_general_days": [0, 1, 1]},
        ),
        ("sunshine_duration", [3599, 3600, 3601], {"gloomy_days": [1, 0, 0]}),
        (
            "precipitation_sum",
            [0.99, 1, 1.01],
            {"wet_days": [0, 1, 1], "pleasant_winter_days": [1, 0, 0], "pleasant_general_days": [1, 0, 0]},
        ),
        ("temperature_2m_max", [14.99, 15, 15.01], {"pleasant_winter_days": [0, 1, 1]}),
        ("temperature_2m_max", [17.99, 18, 18.01], {"pleasant_general_days": [0, 1, 1]}),
        ("temperature_2m_max", [26.99, 27, 27.01], {"pleasant_general_days": [1, 1, 0]}),
    ],
)
def test_daily_thresholds_on_each_side_and_at_equality(monkeypatch, tmp_path, field, samples, counts) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,41,7\n")
    cache = tmp_path / "cache"
    output = tmp_path / "report.csv"
    payload = synthetic_reply(DECEMBER_DATES)
    daily = payload["daily"]
    assert isinstance(daily, dict)
    daily.update(
        sunshine_duration=[8000] * 3,
        daylight_duration=[10_000] * 3,
        temperature_2m_max=[20] * 3,
        precipitation_sum=[0] * 3,
    )
    daily[field] = samples
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))
    args = (str(shortlist), "--cache-dir", str(cache))
    assert run_cli(monkeypatch, "import", *args, "--start", DECEMBER_DATES[0], "--end", DECEMBER_DATES[-1]) == 0
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    for index, day in enumerate(DECEMBER_DATES):
        assert run_cli(monkeypatch, "compare", *args, "--start", day, "--end", day, "--csv", str(output)) == 0
        with output.open() as handle:
            (row,) = list(csv.DictReader(handle))
        for metric, expected in counts.items():
            assert row[metric] == str(expected[index])
            assert row[f"{metric}_valid_days"] == "1"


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


@pytest.mark.parametrize(
    ("command", "options"),
    [
        ("compare", ["--year", "2025"]),
        ("compare-history", ["--end-year", "2025", "--window-years", "1"]),
    ],
)
def test_comparison_cannot_replace_input(monkeypatch, tmp_path, capsys, command, options) -> None:
    shortlist = tmp_path / "input.csv"
    contents = "location_id,name,latitude,longitude\na,Alpha,45,9\n"
    shortlist.write_text(contents)
    alias = tmp_path / "alias.csv"
    alias.hardlink_to(shortlist)
    for output in (alias, shortlist):
        with pytest.raises(SystemExit) as exc:
            run_cli(monkeypatch, command, str(shortlist), *options, "--cache-dir", str(tmp_path), "--csv", str(output))
        assert exc.value.code == USAGE_ERROR_EXIT_CODE
        assert "distinct" in capsys.readouterr().err
        assert shortlist.read_text() == contents


@pytest.mark.parametrize("token", ["NaN", "1e9999"])
def test_invalid_unit_metadata_keeps_diagnostic_json_parseable(monkeypatch, capsys, token) -> None:
    raw = json.dumps(synthetic_reply(DECEMBER_DATES)).replace('"mm"', token)
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, content=raw)))
    assert run_cli(monkeypatch, "diagnose") == 1
    result = json.loads(capsys.readouterr().out, parse_constant=pytest.fail)
    assert result["status"] == "invalid_response"
    assert result["coverage"]["precipitation_sum"]["valid"] == 0
    assert result["coverage"]["sunshine_duration"]["valid"] == len(DECEMBER_DATES)


@pytest.mark.parametrize(
    ("marker", "content"),
    [
        ("grid-archive.json", '{"grid":"future","archive_revision":"1","source":"local"}'),
        ("town-archive.json", "[]"),
        ("model.txt", "unknown"),
    ],
)
def test_bad_cache_identity_is_not_an_era5_report(monkeypatch, tmp_path, capsys, marker, content) -> None:
    cache = ParquetCache(tmp_path, "pilot")
    cache.directory.mkdir()
    (cache.directory / marker).write_text(content)
    with pytest.raises(SystemExit) as exc:
        run_cli(
            monkeypatch,
            "compare",
            PILOT,
            "--year",
            "2025",
            "--cache-dir",
            str(tmp_path),
        )
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    output = capsys.readouterr()
    assert not output.out
    assert "dataset" in output.err


def test_unwritable_export_reports_a_cli_error(monkeypatch, tmp_path, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(
            monkeypatch,
            "compare",
            PILOT,
            "--year",
            "2025",
            "--cache-dir",
            str(tmp_path),
            "--csv",
            str(tmp_path / "missing" / "report.csv"),
        )
    assert exc.value.code == USAGE_ERROR_EXIT_CODE
    output = capsys.readouterr()
    assert "report.csv" in output.err
    assert "Traceback" not in output.err
