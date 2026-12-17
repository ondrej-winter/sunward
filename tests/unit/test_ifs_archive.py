import csv
import json

import duckdb
import httpx
import pytest

from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli, unexpected_request

IFS_DATES = ("2017-01-01", "2017-01-02")
DATE_ARGS = ("--start", IFS_DATES[0], "--end", IFS_DATES[1])


def ifs_reply() -> dict[str, object]:
    reply = synthetic_reply(list(IFS_DATES))
    reply.update(
        hourly_units={"temperature_2m": "°C"},
        hourly={
            "time": [f"{date}T{hour:02}:00" for date in IFS_DATES for hour in range(24)],
            "temperature_2m": list(range(-3, 21)) + list(range(2, 26)),
        },
    )
    return reply


def test_ifs_import_uses_hourly_extrema_and_binds_the_dataset(monkeypatch, tmp_path, capsys) -> None:
    shortlist = tmp_path / "shortlist.csv"
    shortlist.write_text("location_id,name,latitude,longitude\nsanremo,Sanremo,43.81725,7.7772\n")
    cache = tmp_path / "cache"
    opts = ("--cache-dir", str(cache), "--dataset", "test-ifs")

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.params["models"] == "ecmwf_ifs"
        assert request.url.params["hourly"] == "temperature_2m"
        assert request.url.params["daily"].split(",") == [
            "sunshine_duration",
            "daylight_duration",
            "temperature_2m_mean",
            "precipitation_sum",
        ]
        return httpx.Response(200, json=ifs_reply())

    mock_http(monkeypatch, httpx.MockTransport(respond))
    for _ in range(2):
        assert run_cli(monkeypatch, "import", str(shortlist), *opts, *DATE_ARGS, "--model", "ecmwf_ifs") == 0
        summary = json.loads(capsys.readouterr().out)
        assert summary["model"] == "ecmwf_ifs"

    (parquet,) = cache.rglob("*.parquet")
    with duckdb.connect() as database:
        rows = database.execute(
            "SELECT model, temperature_2m_min, temperature_2m_max FROM read_parquet(?) ORDER BY date",
            [str(parquet)],
        ).fetchall()
    assert rows == [("ecmwf_ifs", -3, 20), ("ecmwf_ifs", 2, 25)]
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import", str(shortlist), *opts, "--start", "2017-01-03", "--end", "2017-01-03")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "another model" in capsys.readouterr().err
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    export = tmp_path / "history.csv"
    assert (
        run_cli(
            monkeypatch,
            "compare-history",
            str(shortlist),
            *opts,
            "--end-year",
            "2017",
            "--window-years",
            "1",
            "--csv",
            str(export),
        )
        == 0
    )
    assert "ECMWF IFS model estimate" in capsys.readouterr().out
    with export.open(newline="") as stream:
        assert {record["model"] for record in csv.DictReader(stream)} == {"ecmwf_ifs"}
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "compare-history", str(shortlist), *opts, "--end-year", "2017", "--window-years", "2")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "start on or after 2017-01-01" in capsys.readouterr().err


@pytest.mark.parametrize("legacy_marker", [False, True])
def test_ifs_town_import_rejects_a_different_endpoint_for_new_dates(
    monkeypatch, tmp_path, capsys, legacy_marker
) -> None:
    shortlist = tmp_path / "shortlist.csv"
    shortlist.write_text("location_id,name,latitude,longitude\nsanremo,Sanremo,43.81725,7.7772\n")
    cache = tmp_path / "cache"
    opts = ("import", str(shortlist), "--cache-dir", str(cache), "--dataset", "test-ifs", "--model", "ecmwf_ifs")
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request.url)
        return httpx.Response(200, json=ifs_reply())

    mock_http(monkeypatch, httpx.MockTransport(respond))
    assert run_cli(monkeypatch, *opts, *DATE_ARGS) == 0
    capsys.readouterr()
    (marker,) = cache.rglob("town-archive.json")
    if legacy_marker:
        marker.unlink()
        marker.with_name("model.txt").write_text("ecmwf_ifs\n")
    monkeypatch.setenv("OPEN_METEO_BASE_URL", "https://another.example")
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, *opts, "--start", "2017-01-03", "--end", "2017-01-03")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "another endpoint" in capsys.readouterr().err
    assert len(requests) == 1

    monkeypatch.setenv("OPEN_METEO_BASE_URL", "https://archive.example")
    assert run_cli(monkeypatch, *opts, *DATE_ARGS) == 0
    assert json.loads(marker.read_text()) == {
        "model": "ecmwf_ifs",
        "source": "https://archive.example/v1/archive",
        "archive_revision": "",
    }


@pytest.mark.parametrize(
    ("issue", "state", "valid"),
    [
        ("gap", "incomplete_coverage", 1),
        ("number", "invalid_response", 1),
        ("units", "invalid_response", 0),
        ("timestamp", "invalid_response", 0),
    ],
)
def test_ifs_diagnostic_requires_complete_utc_temperature_samples(monkeypatch, capsys, issue, state, valid) -> None:
    reply = ifs_reply()
    hourly, units = reply["hourly"], reply["hourly_units"]
    assert isinstance(hourly, dict)
    assert isinstance(units, dict)
    match issue:
        case "gap":
            hourly["temperature_2m"][0] = None
        case "number":
            hourly["temperature_2m"][0] = "invalid"
        case "units":
            units["temperature_2m"] = "°F"
        case "timestamp":
            hourly["time"][0] = hourly["time"][1]

    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=reply)))
    assert run_cli(monkeypatch, "diagnose", *DATE_ARGS, "--model", "ecmwf_ifs") == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == state
    assert report["coverage"]["temperature_2m_max"] == {"valid": valid, "expected": 2}
    assert report["coverage"]["precipitation_sum"] == {"valid": 2, "expected": 2}


def test_ifs_diagnostic_rejects_dates_before_2017(monkeypatch, capsys) -> None:
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "diagnose", "--model", "ecmwf_ifs", "--start", "2016-12-31", "--end", "2017-01-01")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "start on 2017-01-01" in capsys.readouterr().err
