#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

compose() {
  docker compose \
    --env-file "$SCRIPT_DIR/.version.env" \
    --env-file "$SCRIPT_DIR/.env.open-meteo" \
    --file "$SCRIPT_DIR/compose.yaml" \
    "$@"
}

usage() {
  printf '%s\n' "Usage: $0 [docker-compose-up-options]" "       $0 --sync {sample|full}" \
    'Startup installs the full archive when missing. --sync downloads to staging only.'
}

fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

configure_archive_paths() {
  archive_override=${OPEN_METEO_DATA_DIR-}
  staging_override=${OPEN_METEO_STAGING_DIR-}
  . "$SCRIPT_DIR/.env.open-meteo"

  archive_dir=${archive_override:-${OPEN_METEO_DATA_DIR-}}
  staging_dir=${staging_override:-${OPEN_METEO_STAGING_DIR-}}
  if [ "${archive_dir#/}" = "$archive_dir" ] || [ "${staging_dir#/}" = "$staging_dir" ]; then
    fail "The archive and staging directories must use absolute paths."
  fi

  archive_dir=$(realpath -m -- "$archive_dir")
  staging_dir=$(realpath -m -- "$staging_dir")
  if [ "$archive_dir" = / ] || [ "$staging_dir" = / ]; then
    fail "The archive and staging directories must be below the filesystem root."
  fi
  case "$staging_dir/" in "$archive_dir/"*) fail "The archive and staging directories must not overlap.";; esac
  case "$archive_dir/" in "$staging_dir/"*) fail "The archive and staging directories must not overlap.";; esac

  export OPEN_METEO_DATA_DIR="$archive_dir" OPEN_METEO_STAGING_DIR="$staging_dir"
}

path_exists() {
  [ -e "$1" ] || [ -L "$1" ]
}

move_archive() {
  sudo mv -T --no-clobber -- "$1" "$2"
  if path_exists "$1"; then
    fail "Could not move $1 to $2."
  fi
}

prepare_staging() {
  if ! path_exists "$staging_dir"; then
    sudo install -d -m 0755 -o 999 -g 999 -- "$staging_dir"
    if [ "$1" = full ] && [ -d "$archive_dir" ]; then
      sudo cp -a --reflink=auto -- "$archive_dir/." "$staging_dir/"
    fi
  fi
  sudo chown -hR 999:999 -- "$staging_dir"
}

check_archive() {
  compose run --rm -T --entrypoint /bin/sh \
    open-meteo -s -- check full < "$SCRIPT_DIR/archive.sh"
}

recreate_with_archive() {
  compose up --detach --force-recreate "$@" open-meteo
  if path_exists "$previous_dir"; then
    move_archive "$previous_dir" "$staging_dir"
  fi
}

mode=start
case "${1-}" in
  --help) usage; exit 0 ;;
  --refresh) mode=refresh; shift ;;
  --sync)
    case "$#:${2-}" in
      2:sample|2:full) mode=sync ;;
      *) usage >&2; exit 2 ;;
    esac
    ;;
esac

configure_archive_paths
archive_parent=$(dirname -- "$archive_dir")
previous_dir="$archive_dir.previous"
case "$staging_dir/" in "$previous_dir/"*) fail "The staging path overlaps $previous_dir.";; esac
case "$previous_dir/" in "$staging_dir/"*) fail "The staging path overlaps $previous_dir.";; esac

sudo mkdir -p -- "$archive_parent"
exec 9< "$archive_parent"
flock -n 9 || fail "An Open-Meteo archive operation is already running in $archive_parent."

# Recover an interruption between parking the old archive and installing the new one.
if path_exists "$previous_dir" && ! path_exists "$archive_dir"; then
  move_archive "$previous_dir" "$archive_dir"
fi
if path_exists "$archive_dir" && [ ! -d "$archive_dir" ]; then
  fail "Open-Meteo archive path is not a directory: $archive_dir"
fi

if [ "$mode" = sync ]; then
  if path_exists "$previous_dir"; then
    fail "Run start.sh to finish the pending archive activation before syncing."
  fi
  prepare_staging "$2"
  compose run --rm open-meteo-bootstrap sync "$2"
  exit 0
fi

if [ "$mode" = refresh ]; then
  compose pull open-meteo
fi

# Keep the old archive until Compose has switched the container's bind mount.
if path_exists "$previous_dir"; then
  if path_exists "$staging_dir"; then
    fail "Cannot finish archive activation while staging exists at $staging_dir."
  fi
  check_archive
  recreate_with_archive "$@"
  [ "$mode" = refresh ] || exit 0
fi

if [ "$mode" = refresh ] || [ ! -d "$archive_dir" ]; then
  prepare_staging full
  filesystem=$(stat -c %d -- "$archive_parent")
  [ "$(stat -c %d -- "$staging_dir")" = "$filesystem" ] ||
    fail "Place archive and staging on the same filesystem."
  if [ -d "$archive_dir" ]; then
    [ "$(stat -c %d -- "$archive_dir")" = "$filesystem" ] ||
      fail "Place the serving archive on the same filesystem as its parent."
  fi
  compose run --rm open-meteo-bootstrap sync full
  (
    export OPEN_METEO_DATA_DIR="$staging_dir"
    check_archive
  )

  if [ -d "$archive_dir" ]; then
    move_archive "$archive_dir" "$previous_dir"
  fi
  move_archive "$staging_dir" "$archive_dir"
  recreate_with_archive "$@"
else
  check_archive
  compose up --detach "$@" open-meteo
fi
