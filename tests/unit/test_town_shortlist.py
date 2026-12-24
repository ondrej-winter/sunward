import csv
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli

CELL = "copernicus_era5:535:751"
ADJACENT = "copernicus_era5:535:752"
DATES = ["2025-12-30", "2025-12-31"]


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def ranked_fixture(tmp_path, monkeypatch) -> tuple[str, ...]:
    towns = tmp_path / "towns.csv"
    towns.write_text(
        "location_id,name,latitude,longitude\n"
        "sanremo,Sanremo,43.81725,7.7772\n"
        "ospedaletti,Ospedaletti,43.80221,7.7183\n"
        "tie,Half-cell tie,43.75,7.875\n"
        "outside,Outside tile,44.5,9\n"
    )
    ranks = _rank_grid(tmp_path, monkeypatch)
    return (
        "shortlist-towns",
        str(towns),
        str(ranks),
        "--end-year",
        "2024",
        "--window-years",
        "2",
        "--period",
        "winter",
        "--max-rank",
        "1",
        "--max-distance-km",
        "25",
    )


def _rank_grid(root: Path, monkeypatch) -> Path:
    shortlist = root / "grid.csv"
    shortlist.write_text(f"location_id,name,latitude,longitude\n{CELL},First,43.75,7.75\n{ADJACENT},Second,43.75,8\n")
    start, end = date(2023, 12, 1), date(2024, 2, 29)
    days = [(start + timedelta(days=index)).isoformat() for index in range((end - start).days + 1)]

    def respond(request: httpx.Request) -> httpx.Response:
        responses = []
        for longitude in request.url.params["longitude"].split(","):
            result = synthetic_reply(days)
            result.update(latitude=43.75, longitude=float(longitude))
            responses.append(result)
        return httpx.Response(200, json=responses)

    options = (str(shortlist), "--cache-dir", str(root / "cache"), "--dataset", "grid")
    with monkeypatch.context() as context:
        mock_http(context, httpx.MockTransport(respond))
        assert (
            run_cli(
                context,
                "import-grid",
                *options,
                "--archive-revision",
                "fixture",
                "--start",
                str(start),
                "--end",
                str(end),
            )
            == 0
        )
    with shortlist.open("a") as handle:
        handle.write("copernicus_era5:538:756,Unobserved,44.5,9\n")
    ranks = root / "ranks.csv"
    assert (
        run_cli(
            monkeypatch,
            "compare-history",
            *options,
            "--end-year",
            "2024",
            "--window-years",
            "2",
            "--reference-id",
            CELL,
            "--csv",
            str(ranks),
        )
        == 0
    )
    return ranks


def test_town_shortlist_round_trip_holds_out_mismatched_cells(monkeypatch, tmp_path, ranked_fixture) -> None:
    provisional = tmp_path / "provisional.csv"
    evidence = tmp_path / "matches.csv"
    assert run_cli(monkeypatch, *ranked_fixture, "--csv", str(provisional), "--evidence", str(evidence)) == 0
    expected_order = ["ospedaletti", "sanremo", "tie"]
    assert [row["location_id"] for row in _read(provisional)] == expected_order
    rows = {row["location_id"]: row for row in _read(evidence)}
    assert rows["ospedaletti"]["shared_grid"] == rows["sanremo"]["shared_grid"] == "yes"
    assert rows["ospedaletti"]["cell_id"] == CELL
    assert rows["tie"]["cell_id"] == ADJACENT
    assert rows["tie"]["cell_rank"] == "1"
    assert rows["outside"]["status"] == "cell_not_ranked"

    def respond(request: httpx.Request) -> httpx.Response:
        reply = synthetic_reply(DATES)
        longitude = float(request.url.params["longitude"])
        reply.update(latitude=43.75, longitude=8.0 if longitude in {7.7183, 7.875} else 7.75)
        return httpx.Response(200, json=reply)

    mock_http(monkeypatch, httpx.MockTransport(respond))
    cache_args = ("--cache-dir", str(tmp_path / "cache"), "--dataset", "verification")
    period = ("--start", DATES[0], "--end", DATES[-1])
    assert run_cli(monkeypatch, "import", str(provisional), *cache_args, *period) == 0
    observed = tmp_path / "observed.csv"
    assert run_cli(monkeypatch, "compare", str(provisional), *cache_args, *period, "--csv", str(observed)) == 0
    observed_towns = {row["location_id"]: row for row in _read(observed)}
    assert observed_towns["sanremo"]["requested_latitude"] == "43.81725"
    assert observed_towns["sanremo"]["returned_grid_cells"] == "[[43.75, 7.75]]"
    assert observed_towns["ospedaletti"]["returned_grid_cells"] == "[[43.75, 8.0]]"
    assert {row["sunshine_hours_valid_days"] for row in observed_towns.values()} == {"2"}

    verified = tmp_path / "verified.csv"
    assessment = tmp_path / "assessed.csv"
    args = (*ranked_fixture, "--verify-with", str(observed), "--csv", str(verified), "--evidence", str(assessment))
    assert run_cli(monkeypatch, *args) == 0
    accepted = _read(verified)
    assert [row["location_id"] for row in accepted] == ["sanremo", "tie"]
    rows = {row["location_id"]: row for row in _read(assessment)}
    assert rows["ospedaletti"]["status"] == "returned_cell_mismatch"
    assert rows["ospedaletti"]["cell_id"] == CELL
    assert rows["ospedaletti"]["observed_cell_ids"] == f'["{ADJACENT}"]'
    assert rows["ospedaletti"]["verification_dataset"] == "verification"
    assert rows["sanremo"]["status"] == "verified"
    assert rows["sanremo"]["shared_grid"] == "no"
    before = (verified.read_bytes(), assessment.read_bytes())
    assert run_cli(monkeypatch, *args) == 0
    assert (verified.read_bytes(), assessment.read_bytes()) == before


def test_shortlist_applies_explicit_rank_and_distance_limits(monkeypatch, tmp_path, ranked_fixture) -> None:
    ranks = Path(ranked_fixture[2])
    rows = _read(ranks)
    for row in rows:
        if row["location_id"] == ADJACENT and row["rank"] == "1":
            row["rank"] = "2"
    with ranks.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    evidence = tmp_path / "matches.csv"
    args = (*ranked_fixture, "--csv", str(tmp_path / "limited.csv"), "--evidence", str(evidence))
    assert run_cli(monkeypatch, *args) == 0
    outcomes = {row["location_id"]: row["status"] for row in _read(evidence)}
    assert outcomes["tie"] == "rank_cutoff"
    assert run_cli(monkeypatch, *args, "--max-distance-km", "7") == 0
    outcomes = {row["location_id"]: row["status"] for row in _read(evidence)}
    assert outcomes["ospedaletti"] == "provisional"
    assert outcomes["sanremo"] == "distance_cutoff"


def test_verification_requires_observations_and_complete_coverage(monkeypatch, tmp_path, ranked_fixture) -> None:
    observed = tmp_path / "observed.csv"
    observed.write_text(
        "location_id,dataset,start_date,end_date,returned_grid_cells,requested_latitude,requested_longitude,"
        "expected_days,missing_days,missing_input_days\n"
        'sanremo,trial,2025-12-30,2025-12-31,"[[43.75,7.75]]",43.81725,7.7772,2,0,1\n'
        'tie,trial,2025-12-30,2025-12-31,"[[43.75,8.0]]",43.75,7.876,2,0,0\n'
    )
    shortlist, evidence = tmp_path / "verified.csv", tmp_path / "verification.csv"
    assert (
        run_cli(
            monkeypatch,
            *ranked_fixture,
            "--verify-with",
            str(observed),
            "--csv",
            str(shortlist),
            "--evidence",
            str(evidence),
        )
        == 0
    )
    assert _read(shortlist) == []
    outcomes = {row["location_id"]: row["status"] for row in _read(evidence)}
    assert outcomes["sanremo"] == "incomplete_coverage"
    assert outcomes["ospedaletti"] == "missing_observations"
    assert outcomes["tie"] == "requested_coordinates_mismatch"


def test_verification_rejects_contradictory_coverage_before_export(monkeypatch, tmp_path, ranked_fixture) -> None:
    observed = tmp_path / "observed.csv"
    shortlist, evidence = tmp_path / "verified.csv", tmp_path / "matches.csv"
    for counts in ("0,0,0", "1,0,0", "2,-1,0", "2,1,2"):
        observed.write_text(
            "location_id,dataset,start_date,end_date,returned_grid_cells,requested_latitude,requested_longitude,"
            "expected_days,missing_days,missing_input_days\n"
            f'sanremo,trial,2025-12-30,2025-12-31,"[[43.75,7.75]]",43.81725,7.7772,{counts}\n'
        )
        with pytest.raises(SystemExit) as exc:
            run_cli(
                monkeypatch,
                *ranked_fixture,
                "--verify-with",
                str(observed),
                "--csv",
                str(shortlist),
                "--evidence",
                str(evidence),
            )
        assert exc.value.code == USAGE_ERROR_EXIT_CODE
        assert not shortlist.exists()
        assert not evidence.exists()
