# C · Full interactive climate explorer

**SUNWARD-SPEC-004 · Draft 1 · 2026-12-22**

Sunward is a personal climate research and destination discovery application.
It helps me find places matching my preferred weather, understand their
historical reliability and decide where and when to stay.

The owner agreed to this direction in the December 22 interview. C includes
the [B MVP](interactive-climate-explorer-mvp-spec.md) (SUNWARD-SPEC-003,
accepted revision 1) and the requirements below. The
[MVP acceptance record](interactive-climate-explorer-mvp-spec.md#acceptance-record)
provides the baseline for AC1.
This document defines the full product target. Candidate data sources and
the proposals at the end remain subject to review.

## Four ways to start

| Starting point | Question the product should answer | Outcome |
| --- | --- | --- |
| Conditions | Where can I reliably spend a sunny, mild December near the sea? | A ranked, explained set of eligible towns and visible coverage gaps |
| Geography | Where within this coastline or region would I prefer to stay? | A map and list constrained to the same towns and dates |
| Comparison | Does this destination improve on Sanremo and Prague in the ways I care about? | Separate differences against both places and the trade-offs across years |
| Investigation | Was a poor winter typical, or did a single long gloomy spell drive the result? | A path from a score to annual results, daily evidence and source coverage |

Each route can lead to the others without rebuilding the search. A town
can belong to several shortlists with personal notes. Returning later should
recover the reasoning as well as the destination.

## Continuity with B

**R1 — Preserve the working search.** Follow B's [hosted operating
model](interactive-climate-explorer-mvp-spec.md#hosted-operating-model--2026-12-28).
Retain its external online map, Tuks IFS archive, server analysis, reusable cache,
download controls, coverage rules and separate personal storage. Carry B
searches, preferences and favourites forward with stable identities and
original scoring semantics. Additional sources and filters start inactive
for an existing search. Report unavailable dependencies before recalculation.

**AC1 → R1.** Run the B acceptance checks in C's basic mode. Open a B
workspace with the same December data. Compare eligibility, order, scores,
reference differences and favourite IDs before and after upgrade. Expect
identical results and zero additional weather requests. Remove a referenced
dataset and check the search definition survives with a visible gap.

## Personal definitions of good weather

**R2 — Preference curves.** Keep B's simple importance choices. Allow
weights from 1 to 10 and a custom curve for an individual preference.
Edit values in the measure's own units and satisfaction from 0% to 100%.
Support a preferred range, gradual penalties and asymmetric trade-offs.
Preview the curve, the observed input and the resulting contribution.
Mandatory conditions remain independent of score.

**R3 — Explain changes.** When editing weights, curves, periods or
references, show how each contributes to a town's result. Save the exact
definitions with a named search. Identify invalid or unavailable rules
without silently replacing them or changing their relative importance.

**AC2 → R2, R3.** Use this illustrative temperature preference, with P1
below. It is an example for testing, independent of the user's defaults.

| Daily high (°C) | 10 | 15 | 18 | 23 | 27 | 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Satisfaction | 0% | 60% | 100% | 100% | 70% | 0% |

At 25 °C expect 85%. With temperature weighted 3 and sunshine scoring 45%
weighted 1, expect 75% overall. Swap the weights and expect 55%. A failed
rainfall requirement still excludes the town. Save and reopen the search,
verify the curve and contributions, then try duplicate input points and
verify an actionable error preserves the previous curve.

## Geography beyond country borders

**R4 — Areas and exclusions.** Support administrative regions and user-drawn
rectangles and polygons. Show, edit, name and reuse the selected geography.
Combine it with country, region and individual town exclusions. Show why a
town was included or excluded. Preserve personal exclusions across sessions
with explicit per-search overrides. Apply geography to towns before grouping
by weather cell.

**R5 — Place characteristics.** Filter or express preferences by elevation,
distance to the sea, island status, population and proximity to a chosen
city. Show units, definition, source and vintage. Keep unknown values visible.
Distinguish town geography from model-cell characteristics, especially for
coastal and mountain towns. When place preferences change the order, show
town ranks separately from B's climate-only cell ranks. On the cell layer,
show how many towns qualify and the range of their scores.

**AC3 → R4, R5.** Draw a polygon within a region, then replace it with a
rectangle covering two towns that share a cell. Check the boundary rule in
P2. Give the towns different elevations and distances to sea. Verify their
weather agrees while their eligibility and scores can differ. Check the
cell count and score range against the town list. Exclude one town and
retain the other. Remove an island classification and verify an
island requirement becomes unknown. Restore the named area after relaunch.

## Broader evidence

**R6 — Expand the measures.** Offer supported measures throughout search,
reliability, comparison, map and details. Make the following families
discoverable with their actual geographic and historical availability.
For each enabled measure document units, day basis, aggregation, required
inputs, interpretation and limitations. Identify unsupported combinations
before retrieval. A placeholder alone does not deliver a measure.

| Target family | Examples to investigate |
| --- | --- |
| Comfort | Apparent temperature, humidity, dew point and muggy days |
| Wind | Speed, gusts and direction |
| Light and sky | Cloud cover, UV, radiation, sunrise, sunset and usable sunshine hours |
| Precipitation | Rain duration and intensity, snowfall and snow cover |
| Sea and swimming | Sea temperature and days within a chosen swimming range |
| Air | Air quality and dust |

**R7 — Additional sources.** Preserve source identity, revision, spatial
support, time resolution and quality flags for every value. Show where
series overlap, where they disagree and which data informed a score. Use
compatible units, dates and locations for comparisons. Require an explicit
choice before changing the source behind a saved criterion. Never silently
splice series to fill gaps. Apply B's estimates, consent and recovery rules
to additional downloads and respect source-specific usage and retention terms.

**AC4 → R6, R7.** For each enabled family trace a displayed measure back
to source observations and independently recompute a period statistic.
Try a coastal and an inland town with sea data available only at the coast.
Expect a documented spatial match at the coast and unavailable evidence
inland. Compare two sources with different date coverage. Check overlap,
gaps, provenance, download estimate and an unchanged saved IFS search.

## Compare and investigate

**R8 — Simultaneous references.** Allow multiple named reference towns
at once. Let a relative condition identify its reference. Show absolute
values, signed differences, favourable direction and coverage for each
pair. Select which reference drives map colours without changing rules
bound to another. Support aligned annual charts and side-by-side comparison
of destinations and observation windows.

**AC5 → R8.** Compare a town with 12 pleasant days against references with
9 and 15. Expect +3 and −3. Switch the map between them while keeping a
requirement of at least two more days than the first. Verify the rule still
passes. Remove a year from the second reference. Only comparisons requiring
its missing evidence lose complete status.

**R9 — Nine sections for a town.** Retain the selected town and search
context when moving among these sections. Make missing evidence and
unavailable external resources explicit.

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

**R10 — Trace a result to the day.** From a statistic, open its contributing
years and dates. Distinguish an individual historical observation from a
calendar-day summary across years. Show the sample behind each summary.
Retain leap days, period boundaries, measured zeros and missing days.
Provide readable values alongside colour and charts.

**AC6 → R9, R10.** Open a town from a comparison and inspect all nine
sections. Follow a tied worst winter into a gloomy spell spanning New Year.
Recount its days and reconcile the annual totals with the overview. Check
February 29 and a missing day in both calendar modes. Follow a map link for
a town with a namesake, verify its coordinates and return to the same view.
An ambiguous article must not open another town's page.

## A durable personal workspace

**R11 — Profiles and sessions.** Support named sets of defaults such as
winter stays, summer holidays and relocation. Apply search overrides
without rewriting profile defaults. Restore the last session's profile,
filters, map position, zoom, layer, selected town and comparison context.
Handle unavailable data or retired IDs without silently selecting a namesake.

**R12 — Collections.** Maintain named shortlists, tags and notes alongside
favourites and saved searches. Add a town to several lists, find it by tag
and compare a list. Removing one membership preserves the town's other
memberships, notes and favourite status.

**R13 — Portable backup.** Export and import personal data independently
of weather and tiles. Include profiles, defaults, exclusions, searches,
areas, curves, references, collections, notes, tags and saved session state.
Preserve identities and relationships. Validate the backup, preview
conflicts and require a resolution before overwriting local work. Leave the
workspace intact on failure or cancellation. Exclude credentials.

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
