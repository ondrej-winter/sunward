import csv
import json
from datetime import date, timedelta

import httpx
import pytest

from sunward.features.climate.adapters import analysis
from tests.unit.test_archive_cli import mock_http, synthetic_reply
from tests.unit.test_pilot_failures import USAGE_ERROR_EXIT_CODE, run_cli, unexpected_request


@pytest.fixture
def history_args(monkeypatch, tmp_path, capsys) -> tuple[str, ...]:
    shortlist = tmp_path / "shortlist.csv"
    towns = "location_id,name,latitude,longitude\nsanremo,Sanremo,43,7\nnice,Nice,44,7\ngenoa,Genoa,45,7\n"
    shortlist.write_text(towns + "absent,Absent,46,7\n")
    imported = tmp_path / "imported.csv"
    imported.write_text(towns)
    start, end = date(2022, 1, 1), date(2024, 12, 31)
    days = [start + timedelta(days=index) for index in range((end - start).days + 1)]
    nice_latitude = 44
    genoa_latitude = 45
    zero_daylight = date(2024, 2, 28)
    missing_input = date(2024, 2, 29)
    missing_date = date(2024, 6, 16)

    def respond(request: httpx.Request) -> httpx.Response:
        latitude = float(request.url.params["latitude"])
        returned = [day for day in days if (latitude, day) != (genoa_latitude, missing_date)]
        payload = synthetic_reply([day.isoformat() for day in returned])
        payload["latitude"] = latitude
        daily = payload["daily"]
        assert isinstance(daily, dict)
        sunshine: list[int | None] = [
            3600 if day.year == end.year and (latitude, day) != (nice_latitude, zero_daylight) else 0
            for day in returned
        ]
        if latitude == genoa_latitude:
            sunshine[returned.index(date(2023, 5, 15))] = None
        daily["sunshine_duration"] = sunshine
        daily["daylight_duration"] = [
            0 if (latitude, day) == (nice_latitude, zero_daylight) else 3600 for day in returned
        ]
        daily["temperature_2m_max"] = [20] * len(returned)
        daily["precipitation_sum"] = [
            None if (latitude, day) == (nice_latitude, missing_input) else 0 for day in returned
        ]
        return httpx.Response(200, json=payload)

    mock_http(monkeypatch, httpx.MockTransport(respond))
    cache = tmp_path / "cache"
    options = ("--cache-dir", str(cache), "--dataset", "historical")
    assert run_cli(monkeypatch, "import", str(imported), *options, "--start", str(start), "--end", str(end)) == 1
    capsys.readouterr()
    mock_http(monkeypatch, httpx.MockTransport(unexpected_request))
    monkeypatch.delenv("OPEN_METEO_BASE_URL")
    return ("compare-history", str(shortlist), *options)


def test_history_weights_complete_periods_and_ranks_by_eligible_periods(
    monkeypatch, tmp_path, capsys, history_args
) -> None:
    # Keep one of the tied locations in a different aggregation batch.
    monkeypatch.setattr(analysis, "HISTORY_LOCATION_BATCH", 2)
    destination = tmp_path / "history.csv"
    args = (
        *history_args,
        "--end-year",
        "2024",
        "--window-years",
        "3",
        "--window-years",
        "2",
        "--rank-by",
        "pleasant-winter-days",
        "--csv",
        str(destination),
    )
    assert run_cli(monkeypatch, *args) == 0
    console = capsys.readouterr().out
    first_export = destination.read_bytes()
    assert "Sanremo" in console
    assert "Winter" in console
    assert "Missing dates" in console
    assert "Missing inputs" in console
    assert "Zero daylight" in console
    assert run_cli(monkeypatch, *args) == 0
    assert capsys.readouterr().out == console
    assert destination.read_bytes() == first_export

    with destination.open() as handle:
        rows = {
            (row["window_years"], row["period"], row["location_id"], row["metric"]): row
            for row in csv.DictReader(handle)
        }
    assert len(rows) == 2 * 13 * 4 * 10
    winter = rows["3", "winter", "sanremo", "pleasant_winter_days"]
    assert winter["value"] == "30"
    assert (winter["valid_days"], winter["expected_days"]) == ("181", "181")
    assert (winter["eligible_periods"], winter["expected_periods"]) == ("2", "2")
    assert (winter["rank"], winter["reference"], winter["status"]) == ("1", "yes", "complete")
    assert rows["3", "winter", "genoa", "pleasant_winter_days"]["rank"] == "1"
    assert winter["window_start"] == "2022-01-01"
    assert winter["window_end"] == "2024-12-31"
    assert "https://archive.example/v1/archive" in winter["archive_sources"]
    assert rows["2", "winter", "sanremo", "pleasant_winter_days"]["value"] == "60"
    assert rows["3", "12", "sanremo", "pleasant_winter_days"]["value"] == "10.333333"
    assert rows["2", "02", "sanremo", "pleasant_winter_days"]["value"] == "14.5"

    partial = rows["3", "winter", "nice", "pleasant_winter_days"]
    assert (partial["value"], partial["valid_days"], partial["eligible_periods"]) == ("0", "179", "1")
    assert (partial["rank"], partial["status"]) == ("", "partial")
    assert partial["ranking_exclusion"] == "Complete periods 1/2 for pleasant-winter-days"
    assert (partial["missing_days"], partial["missing_input_days"], partial["zero_daylight_days"]) == ("0", "1", "1")
    assert rows["3", "winter", "nice", "sunshine_hours"]["status"] == "complete"
    assert rows["3", "02", "nice", "sunshine_hours"]["zero_daylight_days"] == "1"
    assert rows["3", "03", "nice", "sunshine_hours"]["zero_daylight_days"] == "0"
    missing = rows["3", "06", "genoa", "sunshine_hours"]
    assert (missing["missing_days"], missing["missing_input_days"], missing["zero_daylight_days"]) == ("1", "0", "0")
    unavailable = rows["3", "winter", "absent", "pleasant_winter_days"]
    assert (unavailable["value"], unavailable["rank"], unavailable["status"]) == ("", "", "unavailable")
    assert (unavailable["missing_days"], unavailable["missing_input_days"], unavailable["zero_daylight_days"]) == (
        "181",
        "0",
        "0",
    )


def test_one_year_history_and_invalid_windows(monkeypatch, tmp_path, capsys) -> None:
    shortlist = tmp_path / "shortlist.csv"
    shortlist.write_text("location_id,name,latitude,longitude\nsanremo,Sanremo,43,7\n")
    monkeypatch.delenv("OPEN_METEO_BASE_URL", raising=False)
    args = ("compare-history", str(shortlist), "--cache-dir", str(tmp_path / "absent"))
    assert run_cli(monkeypatch, *args, "--end-year", "2025", "--window-years", "1") == 0
    assert "unavailable" in capsys.readouterr().out
    for end, length in (("2025", "0"), ("1", "2"), ("10000", "1")):
        with pytest.raises(SystemExit) as exc_info:
            run_cli(monkeypatch, *args, "--end-year", end, "--window-years", length)
        assert exc_info.value.code == USAGE_ERROR_EXIT_CODE


def test_december_reliability_uses_complete_years_and_preserves_ties(
    monkeypatch, tmp_path, capsys, history_args
) -> None:
    destination = tmp_path / "december.csv"
    args = (
        *history_args,
        "--end-year",
        "2024",
        "--window-years",
        "3",
        "--window-years",
        "2",
        "--reliability",
        "12",
        "--rank-by",
        "pleasant-winter-days",
        "--csv",
        str(destination),
    )
    assert run_cli(monkeypatch, *args) == 0
    console = capsys.readouterr().out
    assert "Worst years" in console
    assert "Longest gloomy run (days)" in console
    sanremo = [" ".join(line.split()) for line in console.splitlines() if "Sanremo" in line]
    assert sanremo[0].endswith("0 2022, 2023 0 14.61354 31 3/3")
    assert sanremo[1].endswith("0 2023 15.5 15.5 31 2/2")
    with destination.open() as stream:
        rows = list(csv.DictReader(stream))
    assert {(row["period"], row["metric"]) for row in rows} == {("12", "pleasant_winter_days")}
    assert len(rows) == 2 * 4
    result = {(row["window_years"], row["location_id"]): row for row in rows}
    full = result["3", "sanremo"]
    assert json.loads(full["yearly_totals"]) == {"2022": 0, "2023": 0, "2024": 31}
    assert json.loads(full["yearly_gloomy_streak_days"]) == {"2022": 31, "2023": 31, "2024": 0}
    assert (full["worst"], full["worst_years"], full["median"], full["rank"]) == ("0", "[2022, 2023]", "0", "1")
    recent = result["2", "sanremo"]
    assert (recent["median"], recent["population_stddev"], recent["longest_gloomy_streak_days"]) == (
        "15.5",
        "15.5",
        "31",
    )
    absent = result["3", "absent"]
    assert (absent["worst"], absent["median"], absent["longest_gloomy_streak_days"]) == ("", "", "")
    assert (absent["yearly_totals"], absent["streak_eligible_periods"], absent["rank"]) == ("{}", "0", "")


@pytest.mark.parametrize(
    "case",
    [
        ("winter", "sanremo", {"2023": 0, "2024": 60}, {"2023": 90, "2024": 31}),
        ("winter", "nice", {"2023": 0}, {"2023": 90, "2024": 31}),
        ("02", "nice", {"2022": 0, "2023": 0}, {"2022": 28, "2023": 28, "2024": 1}),
        ("06", "genoa", {"2022": 0, "2023": 0}, {"2022": 30, "2023": 30}),
        ("05", "genoa", {"2022": 0, "2024": 31}, {"2022": 31, "2024": 0}),
    ],
)
def test_reliability_respects_period_boundaries_and_separate_coverage(
    monkeypatch, tmp_path, history_args, case
) -> None:
    period, location, scores, streaks = case
    destination = tmp_path / "period.csv"
    args = (
        *history_args,
        "--end-year",
        "2024",
        "--window-years",
        "3",
        "--rank-by",
        "pleasant-winter-days",
        "--reliability",
        period,
        "--csv",
        str(destination),
    )
    assert run_cli(monkeypatch, *args) == 0
    with destination.open() as stream:
        row = next(item for item in csv.DictReader(stream) if item["location_id"] == location)
    assert json.loads(row["yearly_totals"]) == scores
    assert json.loads(row["yearly_gloomy_streak_days"]) == streaks
    assert int(row["streak_eligible_periods"]) == len(streaks)
    assert bool(row["rank"]) == (len(scores) == int(row["expected_periods"]))
    if len(scores) == 1:
        assert row["population_stddev"] == "0"


def test_reliability_one_year_has_no_winter(monkeypatch, tmp_path, history_args) -> None:
    destination = tmp_path / "winter.csv"
    args = (*history_args, "--end-year", "2024", "--window-years", "1", "--reliability", "winter")
    assert run_cli(monkeypatch, *args, "--csv", str(destination)) == 0
    with destination.open() as stream:
        rows = list(csv.DictReader(stream))
    assert {row["status"] for row in rows} == {"unavailable"}
    assert {row["expected_periods"] for row in rows} == {"0"}
    assert {row["longest_gloomy_streak_days"] for row in rows} == {""}
