import csv
import json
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
        assert request.url.params["start_date"] == "2024-02-28"
        assert request.url.params["end_date"] == "2024-02-29"
        assert request.url.params["latitude"] == "43.5"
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


def test_offline_rankings_and_export_keep_incomplete_location_visible(monkeypatch, capsys, tmp_path) -> None:
    shortlist = tmp_path / "synthetic.csv"
    shortlist.write_text(
        "location_id,name,latitude,longitude\na,Synthetic A,41,7\nb,Synthetic B,42,7\nc,Synthetic C,43,7\n"
    )
    cache = tmp_path / "cache"
    dates = ["2025-12-31", "2026-01-01"]

    def respond(request: httpx.Request) -> httpx.Response:
        config = {
            "41.0": ([7, 7], 14, [0, 0]),
            "42.0": ([10, 5], 16, [0, 0]),
            "43.0": ([9, 6], 17, [0, None]),
        }
        hours, high, rain = config[request.url.params["latitude"]]
        reply = synthetic_reply(dates)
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
    dates_args = ["--start", dates[0], "--end", dates[-1], "--cache-dir", str(cache)]
    monkeypatch.setattr("sys.argv", ["sunward", "import", str(shortlist), *dates_args])
    assert main() == 1
    capsys.readouterr()
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    for ranking in ("sunny-days", "sunshine-hours", "pleasant-winter-days"):
        output = tmp_path / "comparison.csv"
        monkeypatch.setattr(
            "sys.argv", ["sunward", "compare", str(shortlist), *dates_args, "--rank-by", ranking, "--csv", str(output)]
        )
        assert main() == 0
        assert "ERA5 model estimate" in capsys.readouterr().out
        with output.open() as handle:
            rows = {row["location_id"]: row for row in csv.DictReader(handle)}
        assert [rows[key]["sunny_days"] for key in "abc"] == ["2", "1", "1"]
        assert [rows[key]["sunshine_hours"] for key in "abc"] == ["14", "15", "15"]
        assert [rows[key]["pleasant_winter_days"] for key in "abc"] == ["0", "2", "1"]
        assert rows["c"]["pleasant_winter_days_valid_days"] == "1"
        assert rows["c"]["expected_days"] == "2"
        ranks = {
            "sunny-days": ["1", "2", "2"],
            "sunshine-hours": ["3", "1", "1"],
            "pleasant-winter-days": ["2", "1", ""],
        }
        assert [rows[key]["rank"] for key in "abc"] == ranks[ranking]
        assert rows["c"]["shared_grid"] == "yes"
