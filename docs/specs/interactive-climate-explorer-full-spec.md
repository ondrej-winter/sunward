# C · Full interactive climate explorer

**SUNWARD-SPEC-004 · Draft 1 · 2026-12-22**

Sunward helps me find destinations that suit my weather preferences,
check their historical reliability and decide where and when to stay.

The owner agreed to this direction in the December 22 interview. C extends
the [B MVP](interactive-climate-explorer-mvp-spec.md) (SUNWARD-SPEC-003,
accepted revision 1). Its [acceptance record](interactive-climate-explorer-mvp-spec.md#acceptance-record)
sets the AC1 baseline. Candidate sources and the closing proposals await review.

## Four ways to start

| Starting point | Question the product should answer | Outcome |
| --- | --- | --- |
| Conditions | Where can I reliably spend a sunny, mild December near the sea? | A ranked, explained set of eligible towns and visible coverage gaps |
| Geography | Where within this coastline or region would I prefer to stay? | A map and list constrained to the same towns and dates |
| Comparison | Does this destination improve on Sanremo and Prague in the ways I care about? | Separate differences against both places and the trade-offs across years |
| Investigation | Was a poor winter typical, or did a single long gloomy spell drive the result? | A path from a score to annual results, daily evidence and source coverage |

Switch routes without rebuilding the search. Keep personal notes and
allow a town on several shortlists so I can recover my reasoning later.

## Continuity with B

**R1 — Preserve the working search.** Follow B's [hosted operating
model](interactive-climate-explorer-mvp-spec.md#hosted-operating-model--2026-12-28).
Keep the external map, Tuks IFS archive, server analysis, reusable cache,
download controls, coverage rules and separate personal storage. Preserve
identities and scoring for B searches, preferences and favourites. Start
new sources and filters inactive on existing searches. Report unavailable
dependencies before recalculating.

**AC1 → R1.** Run B's acceptance checks in basic mode. Upgrade a B workspace
with unchanged December data. Expect identical eligibility, order, scores,
reference differences and favourite IDs, with zero new weather requests.
Remove a referenced dataset. The search must survive with a visible gap.

## Personal definitions of good weather

**R2 — Preference curves.** Keep B's simple importance choices. Allow
weights of 1–10 and custom curves per preference. Edit inputs in native
units and satisfaction from 0% to 100%. Support preferred ranges, gradual
penalties and asymmetric trade-offs. Preview curve, observation and score
contribution. Keep mandatory conditions independent of score.

**R3 — Explain changes.** Show how each weight, curve, period or reference
edit affects a town's result. Save exact definitions with named searches.
Flag invalid or unavailable rules. Never silently replace or reweight them.

**AC2 → R2, R3.** Test P1 with this illustrative temperature preference,
independent of user defaults.

| Daily high (°C) | 10 | 15 | 18 | 23 | 27 | 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Satisfaction | 0% | 60% | 100% | 100% | 70% | 0% |

At 25 °C expect 85%. With temperature weighted 3 and sunshine scoring 45%
weighted 1, expect 75% overall. Swap the weights and expect 55%. A failed
rainfall requirement still excludes the town. Save and reopen the search,
verify the curve and contributions, then try duplicate input points and
verify an actionable error preserves the previous curve.

## Geography beyond country borders

**R4 — Areas and exclusions.** Let users view, edit, name and reuse
administrative regions and drawn rectangles or polygons. Combine areas
with country, region and town exclusions. Explain each town's inclusion
or exclusion. Persist personal exclusions with explicit search overrides.
Filter towns before grouping by weather cell.

**R5 — Place characteristics.** Offer filters and preferences for elevation,
distance to sea, island status, population and proximity to a chosen city.
Show units, definition, source, vintage and unknowns. Distinguish towns
from model cells, especially on coasts and in mountains. When place
preferences change order, separate town ranks from B's climate-only cell
ranks. Show qualifying town counts and score ranges per cell.

**AC3 → R4, R5.** Replace a polygon drawn within a region with a rectangle
covering two towns in one cell. Check P2 boundaries. Vary elevation and
distance to sea. Expect identical weather but potentially different
eligibility and scores. Reconcile the cell count and score range with
the list. Exclude one town and keep the other. Remove island status and
expect an unknown island requirement. Restore the named area after relaunch.

## Broader evidence

**R6 — Expand the measures.** Offer supported measures in search,
reliability, comparison, map and details. Show actual geographic and
historical availability for each family below. Document units, day basis,
aggregation, inputs, interpretation and limitations per enabled measure.
Flag unsupported combinations before retrieval. Placeholders alone do
not qualify.

| Target family | Examples to investigate |
| --- | --- |
| Comfort | Apparent temperature, humidity, dew point and muggy days |
| Wind | Speed, gusts and direction |
| Light and sky | Cloud cover, UV, radiation, sunrise, sunset and usable sunshine hours |
| Precipitation | Rain duration and intensity, snowfall and snow cover |
| Sea and swimming | Sea temperature and days within a chosen swimming range |
| Air | Air quality and dust |

**R7 — Additional sources.** Preserve source, revision, spatial support,
time resolution and quality flags per value. Show overlaps, disagreements
and which data contributed to each score. Compare compatible units, dates
and locations. Require explicit choice before changing a saved criterion's
source. Never silently splice series to fill gaps. Apply B's estimates,
consent and recovery rules to new downloads. Respect each source's usage
and retention terms.

**AC4 → R6, R7.** Trace one displayed measure per enabled family to source
observations and independently recompute a period statistic. With sea data
only at the coast, expect a documented coastal match and unavailable inland
evidence. Compare sources with different date coverage. Check overlaps,
gaps, provenance, download estimate and an unchanged saved IFS search.

## Compare and investigate

**R8 — Simultaneous references.** Allow several named reference towns.
Bind each relative condition to its reference. Show absolute values,
signed differences, favourable direction and coverage per pair. Switch
the map reference independently. Align annual charts and compare
destinations and observation windows side by side.

**AC5 → R8.** Compare 12 pleasant days with 9 and 15. Expect +3 and −3.
Switch map references. A requirement of at least two more days than the
first must still pass. Remove a year from the second. Only comparisons
requiring that year lose complete status.

**R9 — Nine sections for a town.** Keep town and search context across
sections. Flag missing evidence and unavailable external resources.

| Section | What I can inspect or do |
| --- | --- |
| 1. Overview | See the match, pleasant days, sunshine, temperature, rainfall and reliability for the stay. |
| 2. Score | Inspect requirements, failures, gaps, weights, curves and contributions. |
| 3. Climate calendar | Explore colour-coded days across years with a legend, numerical values, thresholds and gaps. |
| 4. Historical variability | Compare distributions, annual values, tied extremes, percentiles and dates of gloomy spells. |
| 5. Comparisons | Review each reference, signed differences and aligned charts. |
| 6. Geography | Inspect population, elevation, coast distance, island status, nearby places and surroundings. |
| 7. Data quality | Inspect sources, model resolution, spatial match, shared cells, coverage and limitations. |
| 8. Personal | Favourite, annotate, tag and add the town to named shortlists. |
| 9. External resources | Open the correct location in OpenStreetMap or Google Maps and a matched Wikipedia article where available. |

**R10 — Trace a result to the day.** Open contributing years and dates
from a statistic. Distinguish observations from calendar-day summaries
across years. Show each summary's sample. Keep leap days, period boundaries,
measured zeros and missing days. Pair colours and charts with readable values.

**AC6 → R9, R10.** Open a town from a comparison. Inspect all nine sections.
Trace a tied worst winter to a gloomy spell crossing New Year. Recount
days and reconcile annual totals with the overview. Check February 29 and
a missing day in both calendar modes. Follow a map link for a town with a namesake,
check coordinates and return to the same view. An ambiguous article must
never open another town's page.

## A durable personal workspace

**R11 — Profiles and sessions.** Name default sets for winter stays,
summer holidays or relocation. Keep search overrides separate. Restore
profile, filters, map position, zoom, layer, town and comparison context
from the last session. Never silently substitute namesakes for unavailable
data or retired IDs.

**R12 — Collections.** Keep named shortlists, tags and notes alongside
favourites and saved searches. Support multiple lists per town, tag lookup and list
comparison. Removing one membership preserves all others, notes and
favourite status.

**R13 — Portable backup.** Export and import personal data independently
of weather and tiles. Include profiles, defaults, exclusions, searches,
areas, curves, references, collections, notes, tags and saved session state.
Exclude credentials. Preserve identities and relationships. Validate backups,
preview conflicts and require resolution before overwriting local work.
Failure or cancellation must leave the workspace intact.

**AC7 → R11, R12.** Save a winter search, switch to a summer profile and
change its geography. Put the same town on two lists, tag it, add a note
and remove one membership. Relaunch and verify the last view and surviving
collection. Reopen the winter search and verify its original exclusions,
reference and weights. Check that a retired town ID remains identifiable.

**AC8 → R13.** Restore a backup into an empty workspace without a weather
cache. Compare every personal record and relationship with the original.
Inspect the export for weather, tiles and secrets. Reimport after a local
note edit, cancel at conflict review and verify the edit survives. Repeat
with an explicit resolution, a corrupt file and an unsupported version.
Only the successful import may change the workspace.

## Decisions for review

| Scope | Proposed behaviour or evidence needed |
| --- | --- |
| P1 · R2–R3 | For owner review, interpolate linearly between ordered control points, hold endpoint values outside the range and take the weighted mean of satisfaction percentages. Preserve B's existing effective weights when switching modes. |
| P2 · R4–R5 | For owner review, intersect active area filters, include boundary points and apply exclusions last. Use straight-line distance from town coordinates to the nearest mapped coastline or selected city centre. Label this distance in kilometres. |
| R5–R7 | Before accepting the supported catalogue, verify actual sources, coverage, resolution, permitted use, access costs and retention. Review the viable measures and definitions with the owner, especially muggy days, usable sunshine and coastal matching. No provider or universal coverage is assumed. |
| R13 | Before implementing portability, choose and document a versioned exchange format, supported versions and conflict choices. Test compatibility against saved B searches. |

The full product retains B's historical, personal-use scope. Shared accounts,
cloud sync, forecasting and operating a geographic tile service remain outside
these specifications.
