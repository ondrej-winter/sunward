import csv
import json
import re
from functools import partial
from importlib import import_module

import duckdb
import httpx
import pytest

from sunward.adapters.inbound.cli.__main__ import main

SYNTHETIC_UNITS = {
    "sunshine_duration": "s",
    "daylight_duration": "s",
    "temperature_2m_mean": "°C",
    "temperature_2m_min": "°C",
    "temperature_2m_max": "°C",
    "precipitation_sum": "mm",
}


def synthetic_reply(dates: list[str]) -> dict[str, object]:
    return {
        "latitude": 43.75,
        "longitude": 7.75,
        "utc_offset_seconds": 0,
        "daily_units": {"time": "iso8601", **SYNTHETIC_UNITS},
        "daily": {"time": dates, **{name: [1.0] * len(dates) for name in SYNTHETIC_UNITS}},
    }


def mock_http(monkeypatch: pytest.MonkeyPatch, handler: httpx.MockTransport) -> None:
    client = httpx.Client

    def fake_client(**options: object) -> httpx.Client:
        assert options["follow_redirects"] is False
        return client(transport=handler)

    monkeypatch.setattr(import_module("httpx"), "Client", fake_client)
    monkeypatch.setattr(
        "sunward.features.explorer.adapters.jobs.AsyncClient", partial(httpx.AsyncClient, transport=handler)
    )
    monkeypatch.setenv("OPEN_METEO_BASE_URL", "https://archive.example")


def test_diagnostic_queries_sanremo_and_reports_coverage(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.copy_with(query=None) == httpx.URL("https://archive.example/v1/archive")
        assert dict(request.url.params) == {
            "latitude": "43.81725",
            "longitude": "7.7772",
            "models": "era5",
            "timezone": "UTC",
            "elevation": "nan",
            "start_date": "2025-12-29",
            "end_date": "2025-12-31",
            "daily": ",".join(SYNTHETIC_UNITS),
        }
        return httpx.Response(200, json=synthetic_reply(["2025-12-29", "2025-12-30", "2025-12-31"]))

    mock_http(monkeypatch, httpx.MockTransport(respond))
    monkeypatch.setattr("sys.argv", ["sunward", "diagnose"])

    assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "complete"
    assert report["returned_coordinates"] == [43.75, 7.75]
    assert report["coverage"]["sunshine_duration"] == {"valid": 3, "expected": 3}


def test_import_persists_unique_dates_and_provenance(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text("location_id,name,latitude,longitude\na,Synthetic A,43.5,7.5\n")
    cache = tmp_path / "cache"

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.copy_with(query=None) == httpx.URL("https://archive.example/v1/archive")
        assert dict(request.url.params) == {
            "latitude": "43.5",
            "longitude": "7.5",
            "models": "era5",
            "timezone": "UTC",
            "elevation": "nan",
            "start_date": "2024-02-28",
            "end_date": "2024-02-29",
            "daily": ",".join(SYNTHETIC_UNITS),
        }
        return httpx.Response(200, json=synthetic_reply(["2024-02-28", "2024-02-29"]))

    mock_http(monkeypatch, httpx.MockTransport(respond))
    monkeypatch.setattr(
        "sys.argv",
        [
            "sunward",
            "import",
            str(shortlist),
            "--start",
            "2024-02-28",
            "--end",
            "2024-02-29",
            "--cache-dir",
            str(cache),
        ],
    )
    for _ in range(2):
        assert main() == 0
        summary = json.loads(capsys.readouterr().out)
        assert summary["rows_written"] == len(["2024-02-28", "2024-02-29"])
        assert summary["disk_bytes"] > 0
    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        rows = database.execute(
            "SELECT dataset, location_id, date::VARCHAR, source, requested_latitude, returned_latitude, model "
            "FROM read_parquet(?) ORDER BY date",
            [str(parquet)],
        ).fetchall()
    assert rows == [
        ("pilot", "a", day, "https://archive.example/v1/archive", 43.5, 43.75, "era5")
        for day in ("2024-02-28", "2024-02-29")
    ]


@pytest.mark.parametrize("incomplete", [False, True])
def test_synthetic_offline_report_and_export(monkeypatch, capsys, tmp_path, incomplete) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text(
        "location_id,name,latitude,longitude\na,Synthetic A,41,7\nb,Synthetic B,42,7\nc,Synthetic C,43,7\n"
    )
    imported = tmp_path / "synthetic-import.csv"
    imported.write_text(shortlist.read_text() + "d,Synthetic D,44,7\n")
    cache = tmp_path / "cache"
    dates = ["2025-12-31", "2026-01-01"]

    def respond(request: httpx.Request) -> httpx.Response:
        config = {
            "41.0": ([7, 7], 14, [0, 0]),
            "42.0": ([10, 5], 16, [0, 0]),
            "43.0": ([9, 6], 17, [0, None if incomplete else 0]),
            "44.0": ([8, 8], 17, [0, 0]),
        }
        hours, high, rain = config[request.url.params["latitude"]]
        reply = synthetic_reply(dates)
        if request.url.params["latitude"] in ("43.0", "44.0"):
            reply["latitude"] = float(request.url.params["latitude"])
        reply["daily"] = {
            "time": dates,
            "sunshine_duration": [hour * 3600 for hour in hours],
            "daylight_duration": [36_000, 36_000],
            "temperature_2m_mean": [3, 5],
            "temperature_2m_min": [1, 3],
            "temperature_2m_max": [high, high],
            "precipitation_sum": rain,
        }
        return httpx.Response(200, json=reply)

    mock_http(monkeypatch, httpx.MockTransport(respond))
    dates_args = ["--start", dates[0], "--end", dates[-1]]
    monkeypatch.setenv("SUNWARD_CACHE_DIR", str(cache))
    monkeypatch.setattr("sys.argv", ["sunward", "import", str(imported), *dates_args])
    assert main() == int(incomplete)
    assert any(cache.rglob("*.parquet"))
    capsys.readouterr()

    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request to {request.url}")

    mock_http(monkeypatch, httpx.MockTransport(unexpected))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    for ranking in ("sunny-days", "sunshine-hours", "pleasant-winter-days"):
        output = tmp_path / "comparison.csv"
        monkeypatch.setattr(
            "sys.argv", ["sunward", "compare", str(shortlist), *dates_args, "--rank-by", ranking, "--csv", str(output)]
        )
        assert main() == 0
        console = capsys.readouterr().out
        heading, overview, measurements = console.strip().split("\n\n")
        assert heading == (
            f"pilot | {dates[0]} through {dates[-1]} UTC | Rank by {ranking} | ERA5 model estimate\n"
            "Thresholds  sunny_fraction=0.7, mostly_sunny_fraction=0.5, gloomy_seconds=3600, wet_mm=1, "
            "pleasant_fraction=0.5, pleasant_rain_mm=1, winter_min_c=15, general_min_c=18, general_max_c=27"
        )
        with output.open() as handle:
            rows = {row["location_id"]: row for row in csv.DictReader(handle)}
        assert set(rows) == {"a", "b", "c"}
        assert [rows[key]["sunny_days"] for key in "abc"] == ["2", "1", "1"]
        assert [rows[key]["sunshine_hours"] for key in "abc"] == ["14", "15", "15"]
        assert [rows[key]["pleasant_winter_days"] for key in "abc"] == ["0", "2", "1" if incomplete else "2"]
        assert rows["c"]["pleasant_winter_days_valid_days"] == ("1" if incomplete else "2")
        assert all(row["expected_days"] == "2" for row in rows.values())
        ranks = {
            "sunny-days": ["1", "2", "2"],
            "sunshine-hours": ["3", "1", "1"],
            "pleasant-winter-days": ["2", "1", ""] if incomplete else ["3", "1", "1"],
        }
        assert [rows[key]["rank"] for key in "abc"] == ranks[ranking]
        for key, latitude in (("a", "41"), ("b", "42")):
            row = rows[key]
            assert row["name"] == f"Synthetic {key.upper()}"
            assert row["shared_grid"] == "yes"
            assert (float(row["requested_latitude"]), float(row["requested_longitude"])) == (float(latitude), 7)
            assert json.loads(row["returned_grid_cells"]) == [[43.75, 7.75]]
        assert rows["c"]["shared_grid"] == "no"
        assert_report_parity(overview, measurements, rows)


def assert_report_parity(overview: str, measurements: str, rows: dict[str, dict[str, str]]) -> None:
    labels = {
        "sunshine_hours": "Sunshine (hours)",
        "mean_temperature_c": "Mean temperature (°C)",
        "mean_low_c": "Mean daily low (°C)",
        "mean_high_c": "Mean daily high (°C)",
        "sunny_days": "Sunny days",
        "mostly_sunny_days": "Mostly sunny days",
        "gloomy_days": "Gloomy days",
        "wet_days": "Wet days",
        "pleasant_winter_days": "Pleasant winter days",
        "pleasant_general_days": "Pleasant general days",
    }
    overview_cells = [re.split(r" {2,}", line) for line in overview.splitlines()[1:]]
    metric_cells = [re.split(r" {2,}", line) for line in measurements.splitlines()[1:]]
    assert len(overview_cells) == len(rows)
    assert len(metric_cells) == len(rows) * len(labels)
    for overview_row, row in zip(overview_cells, rows.values(), strict=True):
        assert row["sunshine_basis"] == "ERA5 model estimate"
        requested = f"{row['requested_latitude']},{row['requested_longitude']}"
        [(latitude, longitude)] = json.loads(row["returned_grid_cells"])
        expected = [
            row["rank"] or "—",
            row["name"],
            row["location_id"],
            row["reference"],
            requested,
            f"{latitude:g},{longitude:g}",
            row["shared_grid"],
            row["missing_days"],
            row["missing_input_days"],
            row["zero_daylight_days"],
        ]
        if row["ranking_exclusion"]:
            expected.append(row["ranking_exclusion"])
        assert overview_row == expected
        for key, label in labels.items():
            assert [
                row["name"],
                label,
                row[key] or "—",
                f"{row[f'{key}_valid_days']}/{row['expected_days']}",
                row[f"{key}_status"],
            ] in metric_cells
