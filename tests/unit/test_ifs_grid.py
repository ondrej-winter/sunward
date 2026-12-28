import csv
import json
from calendar import monthrange
from datetime import date
from http import HTTPStatus
lazy from pathlib import Path

import httpx
import pytest

from sunward.features.climate import application
from sunward.features.climate.adapters import archive
from sunward.features.climate.adapters import cache as cache_adapter
from sunward.features.climate.grid import IfsCell
from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli

REFERENCE = "ecmwf_ifs:o1280:656:57"
NICE = "ecmwf_ifs:o1280:658:54"
CENTRES = ((43.83128, 7.760968), (43.690685, 7.330317))
YEAR, MONTH = 2020, 2
DAYS = [date(YEAR, MONTH, day).isoformat() for day in range(1, monthrange(YEAR, MONTH)[1] + 1)]
DATES = ("--start", DAYS[0], "--end", DAYS[-1])


@pytest.mark.parametrize(
    ("town", "centre", "cell_id"),
    [
        ((43.81725, 7.7772), CENTRES[0], REFERENCE),
        ((43.70313, 7.26608), CENTRES[1], NICE),
        ((44.40478, 8.94439), (44.393673, 8.958652), "ecmwf_ifs:o1280:648:65"),
    ],
)
def test_ifs_grid_matches_captured_archive_coordinates(town, centre, cell_id) -> None:
    cell = IfsCell.nearest(*town)
    assert cell.cell_id == cell_id
    assert cell.matches_centre(*centre)
    assert IfsCell.nearest(*cell.centre) == cell


def _reply(latitude: float, longitude: float, *, shifted: bool = False) -> dict[str, object]:
    cell = IfsCell.nearest(latitude, longitude)
    lat, lon = CENTRES[cell.cell_id == NICE]
    reply = synthetic_reply(DAYS)
    daily = reply["daily"]
    assert isinstance(daily, dict)
    daily["daylight_duration"] = [3600] * len(DAYS)
    daily["sunshine_duration"] = [3600 if cell.cell_id == REFERENCE else 1800] * len(DAYS)
    reply.update(
        latitude=lat + 0.001 if shifted else lat,
        longitude=lon,
        hourly_units={"temperature_2m": "°C"},
        hourly={
            "time": [f"{day}T{hour:02}:00" for day in DAYS for hour in range(24)],
            "temperature_2m": list(range(24)) * len(DAYS),
        },
    )
    return reply


@pytest.fixture
def ifs_tile_reports(monkeypatch, tmp_path, capsys) -> tuple[Path, Path, Path]:
    monkeypatch.setattr(cache_adapter, "_COMPLETE_LOCATION_BATCH", 1)
    cells = tmp_path / "cells.csv"
    cells.write_text(
        f"location_id,name,latitude,longitude\n{REFERENCE},Sanremo,43.83128,7.760968\n{NICE},Nice,43.690685,7.330317\n"
    )
    towns = tmp_path / "towns.csv"
    towns.write_text(
        "location_id,name,latitude,longitude\nsanremo,Sanremo,43.81725,7.7772\n"
        "nearby,Nearby town,43.82,7.77\nnice,Nice,43.70313,7.26608\n"
    )
    cache = ("--cache-dir", str(tmp_path / "cache"))
    grid_options = (*cache, "--dataset", "ifs-grid")
    town_options = (*cache, "--dataset", "ifs-towns")
    model = ("--model", "ecmwf_ifs")
    grid_args = ("import-grid", str(cells), *grid_options, *DATES, *model, "--archive-revision", "ifs-test")
    shifted = True
    tiles = []

    def respond(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        assert params["models"] == "ecmwf_ifs"
        assert params["hourly"] == "temperature_2m"
        points = list(zip(params["latitude"].split(","), params["longitude"].split(","), strict=True))
        if params.get("cell_selection") == "nearest":
            tiles.append(len(points))
            return httpx.Response(
                200, json=[_reply(float(lat), float(lon), shifted=shifted) for lat, lon in reversed(points)]
            )
        ((lat, lon),) = points
        return httpx.Response(200, json=_reply(float(lat), float(lon)))

    mock_http(monkeypatch, httpx.MockTransport(respond))
    assert run_cli(monkeypatch, *grid_args) == 1
    assert json.loads(capsys.readouterr().out)["tiles"][0]["status"] == "invalid_response"
    shifted = False
    assert run_cli(monkeypatch, *grid_args) == 0
    assert json.loads(capsys.readouterr().out)["rows_written"] == len(CENTRES) * len(DAYS)
    assert run_cli(monkeypatch, *grid_args) == 0
    assert json.loads(capsys.readouterr().out)["skipped_cells"] == len(CENTRES)
    assert tiles == [2, 2]
    town_import = ("import", str(towns), *town_options, *DATES, *model, "--archive-revision")
    assert run_cli(monkeypatch, *town_import, "ifs-test") == 0
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, *town_import, "another-snapshot")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "another endpoint or archive revision" in capsys.readouterr().err
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    # A shortlist can spell the same IFS Float centres with more digits than the import used.
    with cells.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("location_id", "name", "latitude", "longitude"))
        for cell_id, name, centre in zip((REFERENCE, NICE), ("Sanremo", "Nice"), CENTRES, strict=True):
            writer.writerow((cell_id, name, *IfsCell.nearest(*centre).centre))

    ranks = tmp_path / "ranks.csv"
    assert (
        run_cli(
            monkeypatch,
            "compare-history",
            str(cells),
            *grid_options,
            "--end-year",
            str(YEAR),
            "--window-years",
            "1",
            "--reference-id",
            REFERENCE,
            "--csv",
            str(ranks),
        )
        == 0
    )
    with ranks.open(newline="") as stream:
        winter_month = [
            row for row in csv.DictReader(stream) if row["period"] == "02" and row["metric"] == "sunny_days"
        ]
    assert [(row["location_id"], row["model"], row["rank"], row["archive_revision"]) for row in winter_month] == [
        (REFERENCE, "ecmwf_ifs", "1", "ifs-test"),
        (NICE, "ecmwf_ifs", "2", "ifs-test"),
    ]
    observed = tmp_path / "observed.csv"
    assert run_cli(monkeypatch, "compare", str(towns), *town_options, *DATES, "--csv", str(observed)) == 0
    capsys.readouterr()
    return towns, ranks, observed


def test_ifs_grid_import_ranks_and_verifies_shared_towns(monkeypatch, tmp_path, capsys, ifs_tile_reports) -> None:
    towns, ranks, observed = ifs_tile_reports
    evidence = tmp_path / "matches.csv"
    export = (
        "shortlist-towns",
        str(towns),
        str(ranks),
        "--end-year",
        str(YEAR),
        "--window-years",
        "1",
        "--period",
        "02",
        "--max-rank",
        "2",
        "--max-distance-km",
        "25",
        "--verify-with",
        str(observed),
        "--csv",
        str(tmp_path / "verified.csv"),
        "--evidence",
        str(evidence),
    )
    assert run_cli(monkeypatch, *export) == 0
    assert json.loads(capsys.readouterr().out) == {"verified": 3}
    with evidence.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["location_id"], row["cell_id"], row["shared_grid"]) for row in rows] == [
        ("sanremo", REFERENCE, "yes"),
        ("nearby", REFERENCE, "yes"),
        ("nice", NICE, "no"),
    ]
    assert all(row["verification_archive_revision"] == "ifs-test" for row in rows)
    assert all(row["verification_archive_sources"] == row["archive_sources"] for row in rows)

    with observed.open(newline="") as stream:
        comparisons = list(csv.DictReader(stream))
    for row in comparisons:
        if row["location_id"] == "nearby":
            row["archive_sources"] = json.dumps(["https://another.example/v1/archive"])
        if row["location_id"] == "nice":
            row["archive_revision"] = "another-snapshot"
    with observed.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(comparisons[0]))
        writer.writeheader()
        writer.writerows(comparisons)
    assert run_cli(monkeypatch, *export) == 0
    assert json.loads(capsys.readouterr().out) == {
        "verified": 1,
        "verification_source_mismatch": 1,
        "verification_revision_mismatch": 1,
    }


def test_ifs_grid_retries_transient_errors_and_resumes_only_the_failed_tile(monkeypatch, tmp_path, capsys) -> None:
    cells = tmp_path / "cells.csv"
    cells.write_text(
        f"location_id,name,latitude,longitude\n{REFERENCE},Sanremo,43.83128,7.760968\n{NICE},Nice,43.690685,7.330317\n"
    )
    args = (
        "import-grid",
        str(cells),
        "--cache-dir",
        str(tmp_path / "cache"),
        "--dataset",
        "ifs-grid",
        *DATES,
        "--model",
        "ecmwf_ifs",
        "--archive-revision",
        "ifs-test",
        "--progress",
    )
    delays = []
    requests = []
    responses = {REFERENCE: iter((503, None, 503, 200)), NICE: iter((429, 503, 200))}

    def respond(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        lat, lon = float(params["latitude"]), float(params["longitude"])
        cell_id = IfsCell.nearest(lat, lon).cell_id
        if cell_id == NICE and NICE not in requests:
            output = capsys.readouterr()
            assert output.out == ""
            assert [line.split(" | ", 1)[1] for line in output.err.splitlines()] == [
                "tiles processed 0/2 | cells complete 0/2 (0 cached) | cells to retry 0",
                "tiles processed 1/2 | cells complete 0/2 (0 cached) | cells to retry 1",
            ]
        requests.append(cell_id)
        status = next(responses[cell_id])
        if status is None:
            msg = "Synthetic dropped connection"
            raise httpx.ReadError(msg, request=request)
        return httpx.Response(status, json=_reply(lat, lon))

    monkeypatch.setattr(application, "GRID_TILE_CELLS", 1)
    monkeypatch.setattr(archive, "sleep", delays.append)
    mock_http(monkeypatch, httpx.MockTransport(respond))
    assert run_cli(monkeypatch, *args) == 1
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert "tiles processed 2/2 | cells complete 1/2 (0 cached) | cells to retry 1" in output.err
    assert result["rows_written"] == len(DAYS)
    assert [tile["status"] for tile in result["tiles"]] == ["http_error", "complete"]
    assert result["tiles"][0]["http_status"] == HTTPStatus.SERVICE_UNAVAILABLE
    assert requests == [REFERENCE, REFERENCE, REFERENCE, NICE, NICE, NICE]

    assert run_cli(monkeypatch, *args) == 0
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert "tiles processed 1/1 | cells complete 2/2 (1 cached) | cells to retry 0" in output.err
    assert result["skipped_cells"] == 1
    assert result["rows_written"] == len(DAYS)
    assert requests[-1] == REFERENCE
    assert delays == [0.25, 0.5, 0.25, 0.5]

    assert run_cli(monkeypatch, *args) == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["tiles"] == []
    assert "tiles processed 0/0 | cells complete 2/2 (2 cached) | cells to retry 0" in output.err
    assert len(output.err.splitlines()) == 1
