#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

usage() {
  printf '%s\n' "Usage: $0 [docker-compose-up-options]" "       $0 --sync {sample|full}" \
    'Start the explorer and Open-Meteo. Use refresh.sh to update only the IFS archive and API.'
}

[ "${1-}:${2-}" != "--refresh:--help" ] || { usage; exit 0; }
mode=start
case "${1-}" in
  --help) usage; exit 0 ;;
  --refresh) mode=refresh; shift ;;
  --sync)
    case "$#:${2-}" in
      2:sample|2:full) mode="$2" ;;
      *) usage >&2; exit 2 ;;
    esac
    ;;
esac

[ -f .env ] || fail "Copy .env.example to .env and set SUNWARD_HOST and OPEN_METEO_DATA_DIR."
# Use Compose's own quoting and shell overrides without executing .env as shell code.
settings=$(docker compose config --environment)
archive_dir=$(printf '%s\n' "$settings" | sed -n 's/^OPEN_METEO_DATA_DIR=//p')
version=$(printf '%s\n' "$settings" | sed -n 's/^SUNWARD_VERSION=//p')
case "$archive_dir" in
  /*) ;;
  *) fail "OPEN_METEO_DATA_DIR must be an absolute path." ;;
esac
archive_dir=$(realpath -m -- "$archive_dir")
[ "$archive_dir" != / ] || fail "Use a dedicated IFS directory below the filesystem root."
export OPEN_METEO_DATA_DIR="$archive_dir"

if [ "$mode" = start ] || [ "$mode" = refresh ]; then
  docker network inspect edge >/dev/null || fail "Create the Traefik edge network before starting Sunward."
fi

if [ ! -d "$archive_dir" ]; then
  sudo install -d -m 0755 -o 999 -g 999 -- "$archive_dir"
fi
exec 9< "$archive_dir"
flock -n 9 || fail "An Open-Meteo refresh is already running in $archive_dir."
[ ! -e "$archive_dir/copernicus_era5" ] ||
  fail "Set OPEN_METEO_DATA_DIR to a separate IFS directory. The configured path contains ERA5."

if [ "$mode" = start ]; then
  if [ "$version" = local ]; then
    image=$(docker compose config --images explorer)
    docker build -f Dockerfile -t "$image" ..
  else
    docker compose pull explorer
  fi
  set -- --no-build --wait "$@"
fi

sync_archive() {
  docker compose run --rm -T open-meteo-bootstrap ecmwf_ifs static,temperature_2m,precipitation,direct_radiation \
    --year "$1" --bounding-box 27,-32,82,60 --concurrent 1 --max-concurrent-reads 2
}

start_year=2017
current_year=$(date -u +%Y)
last_complete_year=$((current_year - 1))

check_file() {
  if [ ! -s "$1" ] || [ ! -r "$1" ]; then
    printf 'Expected a nonempty readable IFS file at %s.\n' "$1" >&2
    return 1
  fi
}

check_archive() {
  ifs="$archive_dir/ecmwf_ifs"
  check_file "$ifs/static/HSURF.om" || return 1
  # Completed years may be published as annual files or 21-day chunks.
  chunk_seconds=$((21 * 24 * 60 * 60))
  for year in $(seq "$start_year" "$1"); do
    first_chunk=$(($(date -u -d "$year-01-01" +%s) / chunk_seconds))
    last_chunk=$(($(date -u -d "$year-12-31" +%s) / chunk_seconds))
    for field in temperature_2m precipitation direct_radiation; do
      directory="$ifs/$field"
      if [ -e "$directory/year_$year.om" ]; then
        check_file "$directory/year_$year.om" || return 1
        continue
      fi
      for chunk in $(seq "$first_chunk" "$last_chunk"); do
        check_file "$directory/chunk_$chunk.om" || return 1
      done
    done
  done
}

case "$mode" in
  sample)
    sync_archive "$start_year"
    check_archive "$start_year"
    exit 0
    ;;
  full)
    sync_archive "$start_year-$current_year"
    check_archive "$last_complete_year"
    exit 0
    ;;
esac

if [ "$mode" = refresh ] || ! check_archive "$last_complete_year" 2>/dev/null; then
  sync_archive "$start_year-$current_year"
  check_archive "$last_complete_year"
  if [ "$mode" = refresh ]; then
    exec docker compose up --detach --force-recreate "$@" open-meteo
  fi
  docker compose up --detach --force-recreate open-meteo
  exec docker compose up --detach "$@" explorer
fi
exec docker compose up --detach "$@" open-meteo explorer
