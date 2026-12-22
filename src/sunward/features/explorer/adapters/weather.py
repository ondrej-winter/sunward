"""Compute independent stay measures in bounded Parquet scans."""

from __future__ import annotations

from itertools import batched
from typing import TYPE_CHECKING

import duckdb

from sunward.features.climate.adapters.analysis import HISTORY_LOCATION_BATCH
from sunward.features.climate.domain import Period
from sunward.features.explorer.domain.measures import Measure, Reading

if TYPE_CHECKING:
    from sunward.features.climate.adapters.cache import ParquetCache
    from sunward.features.climate.domain import Location

type Observations = dict[tuple[str, Period, Measure], Reading]

_COLUMNS = {
    "fraction": "CASE WHEN daylight_duration>0 THEN sunshine_duration/daylight_duration*100 END",
    "sunshine": "sunshine_duration/3600",
    "daylight": "daylight_duration/3600",
    "temperature": "temperature_2m_mean",
    "high": "temperature_2m_max",
    "low": "temperature_2m_min",
    "rain": "precipitation_sum",
}
_QUERY = """
WITH intervals AS (
 SELECT unnest(?::DATE[]) AS start_date, unnest(?::DATE[]) AS end_date
)
SELECT location_id,start_date,end_date,count(*),count(*) FILTER(WHERE daylight_duration=0),{expressions}
FROM observations JOIN intervals ON date BETWEEN start_date AND end_date
WHERE dataset=? AND location_id IN (SELECT unnest(?::VARCHAR[]))
GROUP BY location_id,start_date,end_date
"""


def _expression(measure: Measure) -> str:
    # Field names and operators are restricted by Condition. Values are bound separately.
    required = " AND ".join(f"({_COLUMNS[f]}) IS NOT NULL" for f in set(measure.inputs))
    if measure.conditions:
        predicate = " AND ".join(f"({_COLUMNS[c.field]}) {c.operator} ?" for c in measure.conditions)
        if measure.definition.aggregation == "run":
            value = f"string_agg(({predicate})::INTEGER::VARCHAR, '' ORDER BY date)"
        else:
            value = f"sum(({predicate})::INTEGER)"
    else:
        value = f"{measure.definition.aggregation}({_COLUMNS[measure.inputs[0]]})"
    missing = required.replace(
        f"({_COLUMNS['fraction']}) IS NOT NULL", "(sunshine_duration IS NOT NULL AND daylight_duration IS NOT NULL)"
    )
    return f"count(*) FILTER (WHERE {required}),count(*) FILTER(WHERE NOT ({missing})),{value}"


def observe(
    cache: ParquetCache, locations: list[Location], periods: list[Period], measures: tuple[Measure, ...]
) -> Observations:
    """Collect complete totals and explicit reasons for gaps in each observed period."""
    if not periods or not locations or not measures:
        return {}
    unique = list(dict.fromkeys(periods))
    arguments = [
        [p.start for p in unique],
        [p.end for p in unique],
        *(c.threshold for m in measures for c in (m.conditions or ())),
        cache.dataset,
    ]
    query = _QUERY.format(expressions=",".join(_expression(m) for m in measures))
    output: Observations = {}
    with duckdb.connect(config={"threads": 2}) as db:
        for batch in batched(locations, HISTORY_LOCATION_BATCH, strict=False):
            paths = cache.location_files(batch)
            if not paths:
                continue
            db.read_parquet(paths).create_view("observations", replace=True)
            cache.check_requested_coordinates(db, batch)
            cursor = db.execute(query, [*arguments, [p.location_id for p in batch]])
            while rows := cursor.fetchmany(2048):
                for key, start, end, days, zero, *fields in rows:
                    period = Period(start, end)
                    for m, (valid, missing, value) in zip(measures, batched(fields, 3, strict=True), strict=True):
                        if m.definition.aggregation == "run" and value is not None:
                            total = max(map(len, value.split("0")))
                        else:
                            total = value
                        output[key, period, m] = Reading(
                            total if valid == period.days else None, valid, period.days - days, missing, zero
                        )
    return output
