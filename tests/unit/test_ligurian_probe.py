import gzip
import json
import runpy
from pathlib import Path

import httpx
import pytest

from sunward.features.climate.adapters.shortlist import read_shortlist
from sunward.features.climate.grid import IfsCell
from tests.unit.test_archive_cli import synthetic_reply

PROBE = Path(__file__).resolve().parents[2] / "scripts" / "probe_ligurian_tile.py"
EUROPE_SAMPLE = PROBE.parents[1] / "examples" / "ifs-europe-sample.csv"
DAY = "2020-02-29"


def _check_europe(report, requests, cells, mismatch) -> None:
    expected_cells = 19
    towns = report["towns"]
    assert requests == [expected_cells, *([1] * 23)]
    assert len(cells) == report["cell_days"] == expected_cells
    assert len(towns) == len(read_shortlist(EUROPE_SAMPLE))
    assert towns["2729907"]["within_tile"]
    mismatches = [key for key, town in towns.items() if town["predicted_cell_id"] != town["returned_cell_id"]]
    assert mismatches == (["3166848"] if mismatch else [])
    assert towns["3167777"]["shared_cell"] == (mismatch is None)


def _check_liguria(report, requests, cells) -> None:
    expected_cells = 20
    towns = report["towns"]
    assert requests == [expected_cells, 1, 1, 1, 1, 1, 1, 1]
    assert len(cells) == report["cell_days"] == expected_cells
    assert towns["Seborga"]["shared_cell"]
    assert towns["Sanremo"]["shared_cell"]
    assert towns["Ospedaletti"]["within_tile"]
    assert not towns["Ospedaletti"]["shared_cell"]
    assert not towns["Genoa"]["within_tile"]
    assert all(town["predicted_cell_id"] == town["returned_cell_id"] for town in towns.values())


@pytest.mark.parametrize(
    ("sample", "mismatch"), [("liguria", None), ("liguria", "weather"), ("europe", None), ("europe", "cell")]
)
def test_ifs_probe_replays_the_batched_and_individual_archive(monkeypatch, tmp_path, capsys, sample, mismatch) -> None:
    wire_sizes = []
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        assert params["models"] == "ecmwf_ifs"
        assert params["hourly"] == "temperature_2m"
        coordinates = list(zip(params["latitude"].split(","), params["longitude"].split(","), strict=True))
        batched = params.get("cell_selection") == "nearest"
        requests.append(len(coordinates))
        replies = []
        for lat, lon in coordinates:
            cell = IfsCell.nearest(float(lat), float(lon))
            if mismatch == "cell" and (lat, lon) == ("43.8273", "7.69585"):
                cell = IfsCell.nearest(43.80221, 7.71830)
            latitude, longitude = cell.centre
            reply = synthetic_reply([DAY])
            daily = reply["daily"]
            assert isinstance(daily, dict)
            daily["sunshine_duration"] = [2.0 if mismatch == "weather" and not batched else 1.0]
            reply.update(
                latitude=round(latitude, 8),
                longitude=round(longitude, 8),
                hourly_units={"temperature_2m": "°C"},
                hourly={
                    "time": [f"{DAY}T{hour:02}:00" for hour in range(24)],
                    "temperature_2m": list(range(24)),
                },
            )
            replies.append(reply)
        body = gzip.compress(json.dumps(replies[::-1] if batched else replies[0]).encode())
        wire_sizes.append(len(body))
        return httpx.Response(200, stream=httpx.ByteStream(body), headers={"Content-Encoding": "gzip"})

    output = tmp_path / "probe"
    client = httpx.Client
    monkeypatch.setattr("httpx.Client", lambda **options: client(transport=httpx.MockTransport(respond), **options))
    monkeypatch.setenv("OPEN_METEO_BASE_URL", "https://archive.example")
    args = [str(PROBE), "--model", "ecmwf_ifs", "--start", DAY, "--end", DAY, "--output", str(output)]
    if sample == "europe":
        args.extend(("--towns", str(EUROPE_SAMPLE)))
    monkeypatch.setattr("sys.argv", args)
    if mismatch == "weather":
        with pytest.raises(ValueError, match="Tile and shortlist differed"):
            runpy.run_path(str(PROBE), run_name="__main__")
        assert not output.exists()
        return

    if mismatch == "cell":
        with pytest.raises(SystemExit, match="resolved to a different cell"):
            runpy.run_path(str(PROBE), run_name="__main__")
    else:
        runpy.run_path(str(PROBE), run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert (report["model"], report["exact_native_cell_checks"]) == ("ecmwf_ifs", 3)
    assert report["tile_wire_bytes"] == wire_sizes[0] < report["tile_response_bytes"]
    assert (output / "tile.json").stat().st_size == report["tile_response_bytes"]
    assert (output / "tile.csv").stat().st_size == report["csv_bytes"]
    cells = read_shortlist(output / "cells.csv")
    assert all(IfsCell.nearest(cell.latitude, cell.longitude).cell_id == cell.location_id for cell in cells)
    if sample == "europe":
        _check_europe(report, requests, cells, mismatch)
    else:
        _check_liguria(report, requests, cells)
