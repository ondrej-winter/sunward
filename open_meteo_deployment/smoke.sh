#!/bin/sh
set -eu

usage() {
  printf '%s\n' 'Usage: sh smoke.sh [december|january]' >&2
  exit 2
}

[ "$#" -le 1 ] || usage
case "${1-december}" in
  december) dates='["2025-12-29","2025-12-30","2025-12-31"]' ;;
  january) dates='["2025-01-01"]' ;;
  *) usage ;;
esac

base_url=${OPEN_METEO_BASE_URL:?Export OPEN_METEO_BASE_URL}
start=$(printf '%s\n' "$dates" | jq -r '.[0]')
end=$(printf '%s\n' "$dates" | jq -r '.[-1]')
latitude=43.81725
longitude=7.77720
body=$(mktemp)
trap 'rm -f "$body"' EXIT
trap 'exit 1' HUP INT TERM

if ! http_status=$(curl -q --get --globoff --silent --show-error \
  --proto '=http,https' --connect-timeout 5 --max-time 30 --max-filesize 1048576 \
  --output "$body" --write-out '%{http_code}' \
  --data-urlencode "latitude=$latitude" --data-urlencode "longitude=$longitude" \
  --data-urlencode 'models=era5' --data-urlencode 'timezone=UTC' \
  --data-urlencode 'elevation=nan' \
  --data-urlencode "start_date=$start" --data-urlencode "end_date=$end" \
  --data-urlencode 'daily=sunshine_duration,daylight_duration,temperature_2m_mean,temperature_2m_min,temperature_2m_max,precipitation_sum' \
  "${base_url%/}/v1/archive"); then
  printf '%s\n' 'Archive request failed before a complete HTTP response.' >&2
  exit 1
fi

printf 'HTTP %s for %s,%s (%s through %s)\n' "$http_status" "$latitude" "$longitude" "$start" "$end"
case "$http_status" in
  2??) ;;
  *) cat "$body" >&2; exit 1 ;;
esac

jq -s --argjson dates "$dates" '
  def finite: type == "number" and isfinite;
  def within($limit): finite and . >= -$limit and . <= $limit;
  def units:
    {sunshine_duration:"s", daylight_duration:"s", temperature_2m_mean:"°C",
     temperature_2m_min:"°C", temperature_2m_max:"°C", precipitation_sum:"mm"};

  if length != 1 or (.[0] | type) != "object" then error("Expected one JSON object") else .[0] end
  | if .error == true then error(.reason // "Archive API error") else . end
  | . as $reply
  | ($dates | length) as $expected
  | (units | to_entries | map(
      . as $field | $reply.daily[$field.key] as $values
      | {field:$field.key, unit:$reply.daily_units[$field.key], expected_unit:$field.value,
         observations:($values | if type == "array" then length else 0 end),
         valid:($values | if type == "array" then map(select(finite)) | length else 0 end),
         valid_array:($values | type == "array" and length <= $expected and all(.[]; . == null or finite)),
         expected:$expected}
    )) as $fields
  | {latitude, longitude, utc_offset_seconds, dates:.daily.time, fields:$fields,
     result:(if ((.latitude | within(90)) and (.longitude | within(180))
                 and .utc_offset_seconds == 0 and .daily.time == $dates
                 and all($fields[]; .unit == .expected_unit and .valid_array)) | not
             then "invalid_response"
             elif any($fields[]; .valid < .expected) then "incomplete_coverage"
             else "complete" end)}
  | ., (if .result == "complete" then empty else "" | halt_error(1) end)
' "$body"
