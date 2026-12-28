import csv
import json
lazy from pathlib import Path

import duckdb
import httpx
import pytest

from sunward.features.climate.grid import Era5Cell
from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli, unexpected_request

DATES = [f"2024-02-{day:02}" for day in range(1, 30)]
REFERENCE = "copernicus_era5:535:751"


@pytest.fixture
def candidates(tmp_path: Path) -> Path:
    shortlist = tmp_path / "cells.csv"
    cells = [Era5Cell(535, column) for column in range(751, 772)]
    with shortlist.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["location_id", "name", "latitude", "longitude"])
        writer.writerows((cell.cell_id, cell.cell_id, *cell.centre) for cell in cells)
    return shortlist


def _cell_response(latitude: str, longitude: str, *, incomplete: bool = False) -> dict[str, object]:
    result = synthetic_reply(DATES)
    daily = result["daily"]
    assert isinstance(daily, dict)
    seconds = 3600 if longitude == "7.75" else 1800
    daily["sunshine_duration"] = [None if incomplete and day == DATES[-1] else seconds for day in DATES]
    daily["daylight_duration"] = [3600] * len(DATES)
    result.update(latitude=float(latitude), longitude=float(longitude))
    return result


def _history(monkeypatch, options: tuple[str, ...], report: Path) -> dict[tuple[str, str, str], dict[str, str]]:
    assert (
        run_cli(
            monkeypatch,
            "compare-history",
            *options,
            "--end-year",
            "2024",
            "--window-years",
            "1",
            "--reference-id",
            REFERENCE,
            "--csv",
            str(report),
        )
        == 0
    )
    with report.open() as handle:
        return {(row["period"], row["location_id"], row["metric"]): row for row in csv.DictReader(handle)}


def test_grid_import_resumes_unfinished_tiles_and_matches_shortlist(monkeypatch, tmp_path, capsys, candidates) -> None:
    cache = tmp_path / "cache"
    options = (str(candidates), "--cache-dir", str(cache), "--dataset")
    period = ("--start", DATES[0], "--end", DATES[-1])
    grid_args = ("import-grid", *options, "grid", *period, "--archive-revision", "fixture-2024")
    sizes: list[int] = []
    interrupted = True
    offline = False

    def respond(request: httpx.Request) -> httpx.Response:
        if offline:
            return unexpected_request(request)
        if "cell_selection" not in request.url.params:
            return httpx.Response(
                200, json=_cell_response(request.url.params["latitude"], request.url.params["longitude"])
            )
        assert request.url.params["timezone"] == "UTC"
        assert request.url.params["models"] == "era5"
        assert request.url.params["cell_selection"] == "nearest"
        latitudes = request.url.params["latitude"].split(",")
        longitudes = request.url.params["longitude"].split(",")
        assert request.url.params["elevation"].split(",") == ["nan"] * len(latitudes)
        sizes.append(len(latitudes))
        interruption_request = 2
        if interrupted and len(sizes) == interruption_request:
            raise KeyboardInterrupt
        return httpx.Response(
            200,
            json=list(
                reversed(
                    [
                        _cell_response(lat, lon, incomplete=interrupted and lon == "8.0")
                        for lat, lon in zip(latitudes, longitudes, strict=True)
                    ]
                )
            ),
        )

    mock_http(monkeypatch, httpx.MockTransport(respond))
    with pytest.raises(KeyboardInterrupt):
        run_cli(monkeypatch, *grid_args)
    interrupted = False
    assert run_cli(monkeypatch, *grid_args) == 0
    output = capsys.readouterr()
    assert output.err == ""
    resumed = json.loads(output.out)
    expected_cells_from_first_tile = 19
    assert resumed["skipped_cells"] == expected_cells_from_first_tile
    assert resumed["rows_written"] == 2 * len(DATES)
    assert sizes == [20, 1, 2]
    assert run_cli(monkeypatch, *grid_args) == 0
    assert json.loads(capsys.readouterr().out)["rows_written"] == 0
    assert sizes == [20, 1, 2]

    (cache_dataset,) = list(cache.iterdir())
    with duckdb.connect() as database:
        counts = database.execute(
            """
            SELECT count(*), count(DISTINCT (location_id, date)), count(DISTINCT location_id)
            FROM read_parquet(?)
        """,
            [str(cache_dataset / "*.parquet")],
        ).fetchone()
    assert counts == (21 * len(DATES), 21 * len(DATES), 21)

    assert run_cli(monkeypatch, "import", *options, "shortlist", *period) == 0
    offline = True
    monkeypatch.delenv("OPEN_METEO_BASE_URL")

    grid = _history(monkeypatch, (*options, "grid"), tmp_path / "grid.csv")
    shortlist = _history(monkeypatch, (*options, "shortlist"), tmp_path / "shortlist.csv")
    assert grid.keys() == shortlist.keys()
    fields = ("value", "valid_days", "eligible_periods", "status", "rank", "reference")
    assert all(
        [row[field] for field in fields] == [shortlist[key][field] for field in fields] for key, row in grid.items()
    )
    reference = grid["02", REFERENCE, "sunny_days"]
    assert (reference["reference"], reference["value"], reference["rank"]) == ("yes", "29", "1")
    assert reference["archive_revision"] == "fixture-2024"


def test_grid_rejects_mismatches_and_reports_failed_tiles(monkeypatch, tmp_path, capsys) -> None:
    candidate = tmp_path / "cell.csv"
    candidate.write_text(f"location_id,name,latitude,longitude\n{REFERENCE},Cell,43.75,7.75\n")
    options = ("import-grid", str(candidate), "--cache-dir", str(tmp_path / "cache"), "--dataset", "grid")
    period = ("--start", DATES[0], "--end", DATES[-1])
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=_cell_response("43.75", "8.0"))))
    assert run_cli(monkeypatch, *options, *period, "--archive-revision", "v1") == 1
    failed = json.loads(capsys.readouterr().out)
    assert failed["rows_written"] == 0
    assert failed["tiles"][0]["status"] == "invalid_response"
    assert failed["tiles"][0]["cells"] == [REFERENCE]

    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, *options, *period, "--archive-revision", "v2")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "archive revision" in capsys.readouterr().err


def test_grid_and_town_datasets_cannot_be_mixed(monkeypatch, tmp_path, capsys) -> None:
    candidate = tmp_path / "cell.csv"
    candidate.write_text(f"location_id,name,latitude,longitude\n{REFERENCE},Cell,43.75,7.75\n")
    options = (str(candidate), "--cache-dir", str(tmp_path / "cache"), "--dataset")
    period = ("--start", DATES[0], "--end", DATES[-1])
    mock_http(monkeypatch, httpx.MockTransport(lambda _: httpx.Response(200, json=_cell_response("43.75", "7.75"))))
    assert run_cli(monkeypatch, "import", *options, "town", *period) == 0
    assert run_cli(monkeypatch, "import-grid", *options, "grid", *period, "--archive-revision", "v1") == 0
    capsys.readouterr()

    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import-grid", *options, "town", *period, "--archive-revision", "v1")
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "separate --dataset" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc_info:
        run_cli(monkeypatch, "import", *options, "grid", *period)
    assert exc_info.value.code == USAGE_ERROR_EXIT_CODE
    assert "Use import-grid for this dataset" in capsys.readouterr().err
