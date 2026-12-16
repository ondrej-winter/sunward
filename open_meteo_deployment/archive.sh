#!/bin/sh
set -eu
umask 022

usage() {
  printf '%s\n' 'Usage: archive.sh (sync|check) (sample|full)'
}

if [ "$#" -eq 1 ] && [ "$1" = '--help' ]; then
  usage
  exit 0
fi

if [ "$#" -ne 2 ]; then
  usage >&2
  exit 2
fi

action=$1
case "$action" in
  sync|check) ;;
  *) usage >&2; exit 2 ;;
esac
case "$2" in
  sample) chunks='956 973' ;;
  full) chunks=$(seq 956 973) ;;
  *) usage >&2; exit 2 ;;
esac

set -- static/HSURF.om temperature_2m/chunk_974.om
for field in temperature_2m precipitation direct_radiation; do
  for chunk in $chunks; do
    set -- "$@" "$field/chunk_$chunk.om"
  done
done

data_directory=${DATA_DIRECTORY:-./data/}
if [ "${REMOTE_DATA_DIRECTORY+x}" ]; then
  printf '%s\n' 'Unset REMOTE_DATA_DIRECTORY for this local archive.' >&2
  exit 1
fi

if [ "$action" = sync ]; then
  # Lock the mounted directory itself so there is no lock file to clean up.
  exec 9< "$data_directory"
  if ! flock -n 9; then
    printf 'Could not lock the staging directory at %s\n' "$data_directory" >&2
    exit 1
  fi
  if [ ! -w "$data_directory" ]; then
    printf 'Staging directory is not writable at %s\n' "$data_directory" >&2
    exit 1
  fi
  selection=$(IFS=,; printf '%s' "$*")
  ./openmeteo-api sync copernicus_era5 "$selection" --year 2025-2026
fi

for key do
  file="${data_directory%/}/copernicus_era5/$key"
  if [ ! -f "$file" ] || [ ! -r "$file" ] || [ ! -s "$file" ]; then
    printf 'Expected a nonempty readable archive file at %s\n' "$file" >&2
    exit 1
  fi
done

printf 'Verified %s required ERA5 files in %s\n' "$#" "$data_directory"
