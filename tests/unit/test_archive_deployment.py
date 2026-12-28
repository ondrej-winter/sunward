import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

DEPLOYMENT = Path(__file__).resolve().parents[2] / "deploy"
FIELDS = ("temperature_2m", "precipitation", "direct_radiation")
SYNC_ARGS = "run --rm -T open-meteo-bootstrap ecmwf_ifs static,temperature_2m,precipitation,direct_radiation"
REGION_ARGS = "--bounding-box 27,-32,82,60 --concurrent 1 --max-concurrent-reads 2"
RECREATE = "up --detach --force-recreate open-meteo"
Deployment = tuple[Path, Path, dict[str, str]]


def chunk_number(day: date) -> int:
    return (day - date(1970, 1, 1)).days // 21


@pytest.fixture
def deployment(tmp_path: Path) -> Deployment:
    scripts = tmp_path / "deployment"
    scripts.mkdir()
    for name in ("start.sh", "refresh.sh"):
        shutil.copy2(DEPLOYMENT / name, scripts)
    archive = tmp_path / "archive with spaces"
    (scripts / ".env").write_text(f"OPEN_METEO_DATA_DIR='{archive}'\n")

    sample = tmp_path / "sample"
    full = tmp_path / "full"
    static = "ecmwf_ifs/static/HSURF.om"
    for source in (sample, full):
        (source / static).parent.mkdir(parents=True)
        (source / static).write_text("IFS static fixture\n")
        for field in FIELDS:
            variable = source / "ecmwf_ifs" / field
            variable.mkdir()
            years = (2017,) if source == sample else range(2017, 2025)
            for year in years:
                (variable / f"year_{year}.om").write_text("IFS annual fixture\n")
            if source == full:
                for chunk in range(chunk_number(date(2025, 1, 1)), chunk_number(date(2025, 12, 31)) + 1):
                    (variable / f"chunk_{chunk}.om").write_text("IFS chunk fixture\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tools = {
        "flock": '[ "${TEST_LOCKED:-0}" = 0 ]',
        "realpath": """
exec "$TEST_PYTHON" -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$3"
""",
        "date": """
if [ "$*" = "-u +%Y" ]; then
    printf '2026\n'
else
    awk -v day="$3" '$1 == day { print $2 }' "$TEST_DATES"
fi
""",
        "sudo": """
[ "$*" = "install -d -m 0755 -o 999 -g 999 -- $OPEN_METEO_DATA_DIR" ]
mkdir -p -- "$OPEN_METEO_DATA_DIR"
""",
        "docker": """
[ "$*" != "network inspect edge" ] || exit 0
if [ "$1" = build ]; then
    printf '%s\n' "$*" >> "$TEST_LOG"
    exit 0
fi
[ "$1" = compose ]
shift
if [ "$*" = "config --images explorer" ]; then
    printf 'ghcr.io/ondrej-winter/sunward:%s\n' "${SUNWARD_VERSION:-latest}"
    exit 0
fi
if [ "$*" = "config --environment" ]; then
    [ -f .env ]
    printf 'OPEN_METEO_DATA_DIR=%s\n' "${OPEN_METEO_DATA_DIR:-$TEST_ARCHIVE}"
    printf 'SUNWARD_VERSION=%s\n' "${SUNWARD_VERSION:-}"
    exit 0
fi
printf '%s\n' "$*" >> "$TEST_LOG"
if [ "$1" = pull ]; then
    exit "${TEST_PULL_EXIT:-0}"
fi
if [ "$1" = run ]; then
    [ "${TEST_FAIL_SYNC:-0}" = 0 ] || exit 12
    case " $* " in
        *" --year 2017 "*) cp -R "$TEST_SAMPLE/." "$OPEN_METEO_DATA_DIR/" ;;
        *" --year 2017-2026 "*) cp -R "$TEST_FULL/." "$OPEN_METEO_DATA_DIR/" ;;
        *) exit 13 ;;
    esac
fi
""",
    }
    for name, script in tools.items():
        tool = bin_dir / name
        tool.write_text("#!/bin/sh\nset -eu\n" + script)
        tool.chmod(0o755)
    dates = tmp_path / "dates"
    epoch = date(1970, 1, 1)
    dates.write_text(
        "".join(
            f"{day} {(day - epoch).days * 86400}\n"
            for year in range(2017, 2026)
            for day in (date(year, 1, 1), date(year, 12, 31))
        )
    )
    env = os.environ | {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "TEST_ARCHIVE": str(archive),
        "TEST_DATES": str(dates),
        "TEST_FULL": str(full),
        "TEST_SAMPLE": str(sample),
        "TEST_LOG": str(tmp_path / "docker-calls"),
        "TEST_PYTHON": sys.executable,
    }
    env.pop("OPEN_METEO_DATA_DIR", None)
    env.pop("SUNWARD_VERSION", None)
    return scripts, archive, env


def run_script(deployment: Deployment, name: str, *args: str) -> subprocess.CompletedProcess[str]:
    scripts, archive, env = deployment
    return subprocess.run(  # noqa: S603 - fixed local script with fixture arguments and environment
        ["/bin/sh", str(scripts / name), *args],
        cwd=archive.parent,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def calls(deployment: Deployment) -> list[str]:
    log = Path(deployment[2]["TEST_LOG"])
    return log.read_text().splitlines() if log.exists() else []


def sync_call(years: str) -> str:
    return f"{SYNC_ARGS} --year {years} {REGION_ARGS}"


def test_start_bootstraps_once_and_refresh_updates_each_time(deployment) -> None:
    _, archive, _ = deployment
    started = run_script(deployment, "start.sh")
    assert started.returncode == 0, started.stderr
    assert (archive / "ecmwf_ifs" / "static" / "HSURF.om").is_file()
    assert run_script(deployment, "start.sh").returncode == 0
    assert run_script(deployment, "refresh.sh").returncode == 0
    assert run_script(deployment, "refresh.sh", "--wait").returncode == 0
    sync = sync_call("2017-2026")
    assert calls(deployment) == [
        "pull explorer",
        sync,
        RECREATE,
        "up --detach --no-build --wait explorer",
        "pull explorer",
        "up --detach --no-build --wait open-meteo explorer",
        sync,
        RECREATE,
        sync,
        "up --detach --force-recreate --wait open-meteo",
    ]


def test_pinned_explorer_is_pulled_only_on_start_and_never_built(deployment) -> None:
    deployment[2]["SUNWARD_VERSION"] = "v0.1.1"
    assert run_script(deployment, "start.sh").returncode == 0
    assert run_script(deployment, "start.sh", "--force-recreate").returncode == 0
    assert run_script(deployment, "refresh.sh").returncode == 0
    assert calls(deployment) == [
        "pull explorer",
        sync_call("2017-2026"),
        RECREATE,
        "up --detach --no-build --wait explorer",
        "pull explorer",
        "up --detach --no-build --wait --force-recreate open-meteo explorer",
        sync_call("2017-2026"),
        RECREATE,
    ]


def test_source_build_is_explicit(deployment) -> None:
    deployment[2]["SUNWARD_VERSION"] = "local"
    assert run_script(deployment, "start.sh").returncode == 0
    assert calls(deployment) == [
        "build -f Dockerfile -t ghcr.io/ondrej-winter/sunward:local ..",
        sync_call("2017-2026"),
        RECREATE,
        "up --detach --no-build --wait explorer",
    ]


def test_failed_image_pull_stops_before_archive_sync_or_service_changes(deployment) -> None:
    deployment[2]["TEST_PULL_EXIT"] = "1"
    assert run_script(deployment, "start.sh").returncode == 1
    assert calls(deployment) == ["pull explorer"]


def test_sync_only_downloads_ifs_without_starting(deployment) -> None:
    _, archive, _ = deployment
    assert run_script(deployment, "start.sh", "--sync", "sample").returncode == 0
    assert (archive / "ecmwf_ifs/temperature_2m/year_2017.om").is_file()
    assert not (archive / "ecmwf_ifs/temperature_2m/year_2018.om").exists()
    assert run_script(deployment, "start.sh", "--sync", "full").returncode == 0
    assert calls(deployment) == [sync_call("2017"), sync_call("2017-2026")]


@pytest.mark.parametrize("failure", ["sync", "inventory", "lock", "era5"])
def test_failed_refresh_leaves_the_api_running(deployment, failure) -> None:
    _, archive, env = deployment
    missing = f"ecmwf_ifs/direct_radiation/chunk_{chunk_number(date(2025, 6, 1))}.om"
    if failure == "sync":
        env["TEST_FAIL_SYNC"] = "1"
    if failure == "inventory":
        (Path(env["TEST_FULL"]) / missing).unlink()
    if failure == "lock":
        env["TEST_LOCKED"] = "1"
    if failure == "era5":
        (archive / "copernicus_era5").mkdir(parents=True)

    result = run_script(deployment, "refresh.sh")

    expected = 12 if failure == "sync" else 1
    assert result.returncode == expected, result.stderr
    assert calls(deployment) == ([sync_call("2017-2026")] if failure in ("sync", "inventory") else [])
    if failure == "inventory":
        assert missing in result.stderr
