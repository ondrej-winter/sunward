# B · Interactive climate explorer MVP

**SUNWARD-SPEC-003 · Accepted revision 1 · 2026-12-22**

Find European towns where a stay would suit me, see how often the weather
actually met my criteria, compare the results with a familiar place and save
the search. I can start with the weather I want even if I have no destination
in mind.

The owner confirmed the MVP scope and decisions P1–P4 on December 22.
This revision supersedes draft 1. The review clarified how to choose the
best month, compare years with a reference and handle incomplete evidence.
[C · Full product](interactive-climate-explorer-full-spec.md) extends B.
The [acceptance record](#acceptance-record) documents browser and offline
verification completed on December 23, 2026.

## Hosted operating model · 2026-12-28

The primary workflow is now to open a deployed web app. This updates R1,
R13, R16 and the Mac-only scope below for hosted use. Revision 1 and its
acceptance evidence describe the local launcher, which remains available.

The server owns the catalogue, analysis, persistent weather and download
checkpoint. Each browser stores its own favourites, named searches and
preferences in `localStorage` for the current origin. A new browser needs
only the address to use shared weather and control downloads. The explorer
currently requires no login. One Compose project runs the explorer and
Open-Meteo on the same server. The explorer reaches the IFS archive over Docker DNS
and retains the Tuks source identity for cache and checkpoint reuse.
The first start downloads the GeoNames allCountries catalogue automatically.
Later starts reuse it until the operator runs `sunward catalogue refresh`.
Catalogue setup and refresh leave weather retrieval to a separate step.
R14 and R15 still govern retrieval and recovery.
The browser continues to fetch map tiles directly. A server outage prevents
access to the hosted app. An archive or map outage alone must still
allow access to existing observations and personal work.

To check the hosted workflow, open a town for one missing month and save
a favourite. Replace the server container with its data volume attached.
Reload in the same browser and verify the favourite, unchanged weather
coverage and no repeat transfer. A fresh browser profile should see the
same coverage and an empty personal list. Verify that anonymous clients
cannot access results or start a download. See the [deployment guide](../../DEPLOY.md).

## A December search

> In Europe excluding France and Spain, where did December have at least
> two pleasant winter days in at least half the years? Prefer more sunshine
> than Sanremo and less rain. Show me how bad the worst year was.

Choose 2017–2025, inspect eligible towns and near misses on the map, then
check 2021–2025 alongside it. Open a town to see which years passed, why it
ranked where it did and which neighbours share its weather. Save the search
and favourite the town. Adding January should reveal the extra download
before committing to a large import. Search the months separately to find
the better time to visit, or group them for one continuous stay.

The mandatory rule has three steps. Count qualifying days in each December,
mark each December with at least two such days, then require at least five
of nine Decembers (or three of five in the shorter window). Extra sunshine
and lower rainfall can improve a match's rank only after it qualifies.
By default, compare mean December sunshine hours and mean December
precipitation totals with Sanremo. For either preference, I can instead
ask how often the town beat Sanremo in the same December.

## Operating model

**R1 — Launch and connectivity.** One action on the Mac starts the local
Python application and opens its browser interface. The user manages no
separate local service. Analyse weather locally. Normal use needs internet
access for the geographic map and uncached weather. If either service fails,
identify it separately, keep cached search, list, details and saved work
usable and offer a retry. Never present stale results as a new query.

**R2 — Geographic map.** Use an external online map, preferably a free
OpenStreetMap-based service. Show visible attribution and respect the
provider's interactive-use and caching terms. Use ordinary browser caching.
Exclude local or self-hosted basemaps, tile prefetch and offline map packs.
Keep the provider replaceable independently of the weather data.

**AC1 → R1, R2.** Launch from a stopped app. In the browser, verify the
external map requests and attribution. Block the map host and compare two
cached towns. Restore it, block Tuks and request an uncached month. Verify
the map still works, the gap is labelled and retry works after reconnection.

## Search area and dates

**R3 — Towns and area.** Search by name, disambiguate by country and
location, and retain stable GeoNames IDs. Search the supported European
area, selected countries or the visible area explicitly applied as a filter.
Following the 2026-12-25 scope update, start with all supported European
countries, including France and Spain. Build new catalogues from GeoNames
`allCountries.zip` and `countryInfo.txt`. Retain all European class `P`
records regardless of population, including neighbourhoods and historical
places. Keep class `A` administrative features separately for lookup.
Preserve feature codes and administrative codes 1–4 on both sets.
Preserve saved exclusions and per-search overrides. Match towns to native
IFS centres at most 9 km away. Preserve the original `cities500.zip` source,
country exclusions and 25 km cutoff for the December study replay.
The [CLI catalogue](../../README.md#build-the-european-catalogue)
is independent of weather downloads and saved search preferences.
Apply exclusions to towns before deriving the distinct native IFS cells. Retain a cross-border cell for any remaining
town. Show when a town lies outside available catalogue or archive coverage.
Use the [dated GeoNames catalogue and matching rules](european-climate-explorer-follow-on.md#matching-rules-for-a-selected-shortlist).
Record the catalogue version, attribution, archive bounds and distance
cutoff so the search area can be reproduced.

**R4 — Stay and observation window.** Choose any month, multiple months,
a season, a recurring inclusive month/day range, or a specific historical
date or inclusive interval. Select historical years separately for recurring
stays. Show the effective UTC dates, archive limits and expected occurrences.
Compare windows separately. A fixed interval has one occurrence and conveys
no multi-year evidence.

Include only occurrences wholly inside the window. Label December–February
by January's year. Include February 29 when present. Apply P1 to other
boundaries. Separate months are alternative stays in one result list (R8).
A continuous group has one set of dates and one evaluation per occurrence.

**AC2 → R3.** Use a catalogue with duplicate names, French and Spanish
islands and a cell shared across a border. Verify town identities and cell
counts before and after a search-only override. A fresh search retains the
saved defaults. Panning alone leaves the applied geography unchanged.
Verify GeoNames attribution and that the recorded catalogue and matching
settings reproduce the same town and cell IDs.

**AC3 → R4.** Inspect the date preview for 2017–2025 and 2021–2025.
Expect nine and five Decembers, eight and four winters and eight and four
December 20–January 5 stays of 17 days each. A winter in a single calendar
year has no complete occurrence. Selecting February 29, 2024 alone gives
one day. Check multi-month and recurring leap-day choices against P1.

## What counts as a match

**R5 — Daily conditions and period measures.** Start with the six daily
fields and [metric definitions](european-climate-explorer-spec.md#metric-definitions)
from SUNWARD-SPEC-001. Use the [IFS historical rules](european-climate-explorer-follow-on.md#historical-comparison)
from SUNWARD-SPEC-002, including 24 verifiable hourly readings for daily
temperature extrema. Keep IFS separate from the ERA5 pilot.

| Input | What the user can ask for |
| --- | --- |
| Sunshine and daylight duration in seconds | Sunshine hours, daylight fraction with sun, sunny, mostly sunny and gloomy days, longest gloomy spell |
| Daily mean, minimum and maximum temperature in °C | Average temperature, lows, highs, extremes and days inside a temperature range |
| Precipitation in mm | Period total and wet or dry days |
| Combined daily conditions | Pleasant winter and general days, or a count of days meeting all chosen conditions together |

Expose thresholds, units and inclusive or exclusive comparisons. Evaluate
before rounding. A daily conjunction must hold on the same UTC day. A
monthly total is evaluated across the month. Give each measure an identity,
required inputs, unit, aggregation and coverage rule so new measures can
extend a search without redefining saved ones.

**R6 — Reliability per criterion.** For each measure choose the mean,
median, best, worst, percentile or fraction of complete occurrences meeting
a target. Specify which direction is favourable. Show the annual values,
all tied extreme years, population standard deviation and sample size.
Weight complete occurrences equally. Show empirical frequencies as counts
and percentages of observed periods. Make clear these describe history
and provide no forecast.

Use the [gloomy spell rules](european-climate-explorer-follow-on.md#year-to-year-reliability)
for each continuous stay. Reset at its boundaries. A run can cross New Year
within a stay. Show its independent sunshine sample and longest observed run.

**R7 — Coverage.** Show valid and expected days and complete and expected
occurrences per measure. Distinguish missing dates, missing inputs, zero
daylight and measured zero. Show partial summaries with their denominators
and mark a measure unavailable when no occurrence qualifies. Incomplete
evidence cannot earn a pass or rank for a criterion that needs it.
An unrelated missing measure leaves valid criteria usable.

**AC4 → R5, R7.** Check a day with 50% sunshine, a 15 °C high and 0.9 mm
of rain. It qualifies as pleasant winter weather. At 1 mm it fails. Splitting
sun and warmth across two days cannot earn a combined day. Remove one hourly
temperature and verify the extrema become unavailable while the rainfall
total remains usable.

**AC5 → R6, R7.** With five complete annual counts of 0, 0, 2, 3 and 5,
expect mean and median 2, two years tied at zero, population deviation
√3.6 and 3/5 (60%) at or above two. Check P2 for percentiles. Reverse the
direction for rainfall so the lowest total is best. Remove an input in one
year and verify a labelled four-year sample and withheld rank.

**AC6 → R6, R7.** Give December 31 and January 1 zero sunshine and all
other days at least one hour. Expect a two-day winter run and a one-day
run in each month. Zero daylight prevents fraction-based scoring but keeps
that run. Missing sunshine on January 1 excludes that winter from the run
sample.

**R8 — Requirements and preferences.** Combine absolute targets, period
expectations, reliability and reference differences in one search. Mark each
criterion mandatory or assign a preference importance of low, medium, high
or critical. Even critical preferences affect ranking only. Show eligible
matches, optionally visible near misses with failed rules, and insufficient
data separately. Show a genuine empty result when no candidate qualifies.
Never silently relax a rule or discard a missing preference.

Evaluate every mandatory rule independently within the same stay.
A stay passes only when all mandatory rules pass. One known failure makes
it a near miss even if another rule is unknown. Otherwise any unknown
mandatory result means insufficient data. If only preference evidence
is incomplete, show that the requirements passed but leave that stay
unscored and unranked by preference.

For separate months, evaluate each month across its own occurrences.
One passing month qualifies the town. Show all passing months and identify
failures and gaps by month. Without a pass, show insufficient data if any
month could still qualify, otherwise a near miss. A month without a complete
occurrence is unavailable. Keep observation windows independent.

**R9 — Explain the order.** Show the actual value, target, result, weight
and contribution for each rule. Explain the total and ties. Recompute from
the same observations when weights or thresholds change. Allow direct
sorting by an individual measure alongside preference ranking. Keep ranks
for distinct cells separate from the number of towns displaying those ranks.
Identify the month used for a direct metric sort or map layer when several
months are shown. Manual sorting leaves the preference ranks intact.

Use the highest preference score among qualifying months. Identify every
month attaining it. Never combine contributions from different months.
For a month that could still qualify, count all unknown preferences as
met only to determine its highest possible score. If it could beat the
best complete score, retain eligibility and known monthly results but
withhold the overall score and preference rank. Do the same when no
qualifying month has a complete score.
A known 100 cannot be beaten. In that case retain the rank and flag any
unresolved months that could tie. Without preferences, show all qualifying
months without naming a best month by score.

**AC7 → R8, R9.** Give a town every preference and one failed mandatory
rule. Verify it can appear only as a near miss. Hide misses and check the
remaining totals. For two eligible towns matching opposite preferences,
swap their importance and check the order reverses with unchanged eligibility.
Remove one preference input and check the affected town stays eligible
without a score. Verify equal scores tie and a search with no preferences
still returns eligible towns. Check arithmetic against P3.

## Explore and compare

**R10 — Linked map and list.** Automatically move from a regional heatmap
to native O1280 weather cells to town markers as the user zooms in. Offer
manual selection of each layer and a return to automatic mode. Preserve the
search and selection. Link a ranked list to the same results. Show a legend
for score, metric or reference difference with units, direction, eligibility
and missing coverage. Provide text equivalents for colour distinctions.

Describe the heatmap aggregation and contributing cell count. Count each
represented cell once. Avoid implying continuous weather observations over
unsampled areas. Identify shared cells and keep individual towns selectable.

**R11 — One reference.** Start with Sanremo, Italy. Allow any supported
town as the active reference, even if it falls outside the candidate area
or fails a mandatory rule. Compare selected towns side by side with it
using identical dates, definitions and units. Show raw values and signed
candidate minus reference differences. Allow relative criteria and map
colouring. Display whether higher or lower is preferable. If reference
coverage is inadequate, retain absolute results and mark affected differences
and rules unknown.

Choose the comparison independently for each relative requirement or
preference. Use the same period measure on both sides.

- **Difference of means (default).** Subtract the reference mean from
  the candidate mean across the window. Apply the rule to that difference.
- **Frequency of wins.** Pair occurrences by the same UTC stay dates.
  Apply the signed difference rule to each pair, then test the fraction
  meeting it against the chosen frequency target. Show the count, paired
  sample and expected occurrences. Equality fails a strict comparison.
  Each rule counts its own wins, which can occur in different years.

Both methods require complete evidence for the measure on both sides
for every expected occurrence to decide a rule. Show partial paired
evidence separately. Never compare averages drawn from different years.

**R12 — Town detail.** From either view open the weather summary, score
breakdown, variability, reference comparison and data quality. Include
pleasant days, sunshine, temperature and rain. Show model, nominal resolution,
revision, dates, coverage, town and cell coordinates, distance to centre,
shared towns and any matching or verification warning. Identify model
estimates. Allow towns mapped to a native cell to appear in results using
cached cell data. Distinguish a predicted match from one independently
verified at the town coordinates and show the dates checked. Withhold a
known mismatched assignment pending resolution without suppressing other
towns in that cell.

**AC8 → R10, R12.** Zoom through all three layers, force each layer and
return to automatic. Select Sanremo and Seborga. Check two town identities,
one contributing cell, distinct distances and identical weather. Inspect an
unsampled area and a mismatched town for explicit coverage warnings.
With a controlled pair sharing a cell, verify only one town for a single
month. Keep both selectable, label only the checked month as verified and
make no further weather requests. Introduce a conflicting returned cell
for that town and verify only its assignment is withheld.

**AC9 → R11, R12.** Compare a town with 40 mm of rain against a reference
with 55 mm. Verify −15 mm in the list, detail, map and a relative rule.
Swap the towns and expect +15 mm. Remove reference coverage and verify
the comparison loses its delta while the town retains its 40 mm.

## Weather retrieval and saved work

**R13 — Reuse before retrieval.** Check the persistent local weather cache
before requesting missing observations from the existing Tuks Open-Meteo
archive. Respect dataset, endpoint, model, archive revision, location or cell
identity, coordinates and UTC dates. Keep incompatible observations separate.
Deduplicate shared cells. A complete repeat search makes zero weather
requests, including after relaunch. Map requests are separate.

**R14 — Control traffic.** Automatically retrieve only gaps within the
validated P4 limit. For other work first show the scope, cached
and missing coverage, estimated requests, transfer and elapsed time with
assumptions or uncertainty. Require explicit start for that scope. Declining
keeps cached results available. Panning, zooming and background restoration
cannot trigger a bulk import.

**R15 — Recoverable background work.** During a download keep exploration
usable. Show progress, failures and remaining gaps. Support pause, resume
and recovery after interruption. Persist validated observations incrementally,
bound retries, and skip completed work on restart. Refresh affected results
without moving the user back to an earlier search.

**R16 — Personal workspace.** Persist favourites by town ID, named searches
and preferences in the current browser profile, independently of replaceable
weather data. Clearing site data removes these records. A failed save must
be visible and leave prior items usable. Save the applied
geography and exclusions, dates, windows, thresholds, criteria, weights,
reference and view choices. Preserve month grouping, each relative rule's
method and frequency target, measure definitions and scoring semantics.
Retain the source and catalogue identities needed to detect changes.
Reopening restores the query and discloses data changes or unavailable
inputs. Allow edits and removal. Clearing weather preserves personal work.

**AC10 → R3, R9, R10, R13.** Replay the [December study](european-climate-explorer-follow-on.md#december-reliability-x2)
with a weather request counter. Start without mandatory filters or
preferences. Use the December 16, 2026 GeoNames Europe inputs, excluding
FR and ES, the study's 25 km cutoff and IFS dataset
`ifs-europe-no-fr-es-december` at revision `tuks-ifs-observed-2026-12-17`.
For 2017–2025 expect 77,099 towns, 30,401 cells and 8,481,879 cell-days.
Sort by mean pleasant winter days and reconcile the CLI export. Expect
30,284 ranked cells and 117 with undefined fractions in each window.
Sanremo has 11 pleasant days across nine
Decembers and six across the last five. Run AC13, relaunch and reweight
the preferences with zero weather requests throughout. A different archive
revision must report separate coverage.

**AC11 → R13, R14, R15.** Record transfer size and latency for a single
uncached town and month before enabling P4. With a controlled archive,
start with AC10's December data and no January data. Open a town in that
study for January 2025. Verify automatic retrieval of its 31 cell-days
alone. Add January as a separate month for 2017–2025 across the study.
Expect 8,481,848 missing cell-days (30,401 × 9 × 31 minus 31). Decline
and verify zero bulk requests. Start explicitly, explore cached results,
pause, interrupt and resume. Simulate a failed batch and verify visible gaps,
bounded retries and the same final unique rows as a clean run. Also try
two missing months for a single town and an unknown request size.
Both require an estimate and explicit start. Check that
panning, zooming and restoring a saved search start no bulk work.

**AC12 → R16.** Save the example search and a favourite. Change defaults,
relaunch and check the saved search retains its own settings. Clear weather
in a test workspace. Reopen the favourite and search, verify the missing
coverage and confirm personal data survives. Edit and remove each saved item
and verify persistence after relaunch. Repeat with separate months and a
mix of comparison methods. Check the grouping, target frequency, winning
months and scores survive relaunch with the same observations.

**AC13 → R5–R9, R11, R13.** Apply the example's mandatory rule to AC10.
Count each native cell once and each mapped town once in its own total.
Sanremo passes in four of nine and two of five Decembers. It remains the
reference even though it fails both windows.

| Window | Passing cells | Passing towns | Failed cells | Insufficient cells |
| --- | ---: | ---: | ---: | ---: |
| 2017–2025 | 2,405 | 5,909 | 27,879 | 117 |
| 2021–2025 | 2,486 | 6,065 | 27,798 | 117 |

Add two strict preferences for more sunshine hours and less precipitation
than Sanremo. Compare the cells scoring 100 under each method. For frequency,
require each preference to win in at least half the Decembers.

| Window | Both means win | Both frequencies pass | Cells in both sets |
| --- | ---: | ---: | ---: |
| 2017–2025 | 966 | 1,037 | 908 |
| 2021–2025 | 814 | 1,077 | 733 |

In the longer window the 966 cells represent 2,148 towns. Verify they
share first rank, appear by name then ID and can be sorted manually.
Switching methods changes neither eligibility nor the cached observations.

**AC14 → R6–R9, R11.** Use three matched Decembers with sunshine differences
of +10, −1 and −1 hours and precipitation differences of −1, −1 and +10 mm.
With strict comparisons, only sunshine wins on average. Switch only rain
to a frequency of at least half. Both preferences now pass. Switch sunshine
too and verify only rain passes. Remove one reference rainfall total.
Show the two remaining pairs and mark the rain rule unknown. Keep absolute
values and sunshine usable. With all mandatory rules met, expect an
eligible town without a preference score. Make rain mandatory and expect
insufficient data. Restore the missing value, then replace one of the
two −1 mm differences with zero. Only one of three rain comparisons passes.

**AC15 → R4, R7–R10.** Select December and January separately. With all
requirements met, give A monthly scores of 100 and 0 and B scores of 75
and 75. Expect A first with December highlighted, B second with both months
highlighted and both passing months visible for each. Check the list and map.
Remove January's evidence. A retains 100 with a possible tie flagged.
B remains eligible with December's 75 visible and no overall rank.

Restore January with a failed mandatory rule for B. December alone earns B a
rank. Give another town two requirements with only one passing each month,
alternating which passes. It is a near miss. Remove evidence for its sole
failed rule in January and expect insufficient data. Group the months as
one continuous stay and verify the rules run once per December–January
occurrence, with no choice of a better month.

## Confirmed decisions and boundaries

The owner confirmed these defaults during the December 22 review.

| Decision | Behaviour |
| --- | --- |
| P1 · R4, R8–R9 | Evaluate selected months separately in one list unless grouped as a continuous stay. Any passing month qualifies the town. Rank by its best qualifying month. Label cross-year stays by end year. Skip non-existent recurring February 29 endpoints and show skipped years. A February 29 search in 2017–2025 has two occurrences. |
| P2 · R6 | Use linear interpolation at index `(n − 1) × p/100` in ascending data. The 90th percentile in AC5 is 4.2. |
| P3 · R8–R9 | Assign low, medium, high and critical weights of 1, 2, 3 and 4 respectively. Award full weight when met and zero on failure. Score = 100 × earned weight / total configured preference weight. Meeting only the high of two preferences (high and low) earns 75. A known mandatory failure takes precedence over unknowns, which remain visible. With no preferences, omit the score. Tie on unrounded values and order tied towns by name then ID. |
| P4 · R14 | Automate at most one explicitly opened town's missing cell for one calendar month in one year. Apply the limit to the entire action, including reference gaps. Estimate larger or uncertain work and require explicit start. Review measured traffic and latency before enabling automatic retrieval. |

Provider selection and zoom boundaries remain implementation decisions.
Verify current terms for the chosen map service, including the
[OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/)
if using its public raster tiles. Validate layer transitions against the
December study before fixing zoom defaults.

B covers personal historical research on the Mac. Forecasting, a public
multi-user service and a preloaded Europe-wide weather archive are outside
scope. The existing CLI remains usable independently. Advanced scoring,
geography, sources, investigation and collections belong to C.

## Acceptance record

The following results cover revision 1 on December 22–23, 2026.
See [Verify the explorer](../../README.md#verify-the-explorer) to repeat
the checks.

- **Clean build.** At `d961a7d`, a fresh offline install from locked caches
  passed CLI startup, UI formatting, type checks, two unit tests, the
  production build and eight isolated Chromium tests. `make quality` passed
  201 tests with 95.99% coverage and all five import contracts. The build
  warned about a large JavaScript chunk and Lucide directives. The optional
  `fsevents` script remained disabled.
- **Mac and browser.** Safari showed Sanremo with 31/31 days. The local
  server restarted on the same port after Control-C. All 20 full-catalogue Chromium tests
  passed at `f854db8`. With both hosts blocked in Chromium 161, reloading
  restored the saved search, selected town, first rank and 5,909 eligible
  towns alongside the map outage notice. A separate empty-cache launch
  showed 279 missing Sanremo dates, no ranks and an idle queue.
- **Offline replay.** All seven December checks passed at `d961a7d` in
  99.42 s with the pinned GeoNames files. The transport counter detected
  a deliberate test request and recorded zero attempts during replay.
  The initial API measurement took 8.037 s cold and 9 ms warm for a
  6,044-byte first page. During recovery it took 15.32 s cold and 12 ms warm.

The table distinguishes checks of the running browser app from controlled
data cases in the [Python suite](../../tests/unit/). The [browser suite](../../web/e2e/)
runs against assets served by Python. The [December replay](../../tests/replay_december.py)
checks the CLI and the API with archive traffic trapped at the transport.
The [January rehearsal](../../tests/recover_january.py) substitutes decoded
observations before publishing real Parquet files in temporary copies.

| Check | Evidence |
| --- | --- |
| AC1 | Safari cold launch, stop and relaunch. Live Chromium map requests and visible attribution. Isolated browser tests block each service separately and retry it. |
| AC2 | GeoNames input hashes and all 78,639 ID, cell and status combinations matched. Fixture cases cover duplicate names, islands and a retained cross-border cell. Chromium changes defaults separately from applied geography. |
| AC3 | Calendar and API fixtures check both windows, winter, recurring boundaries, leap days and no complete stay. Chromium previews and applies UTC dates. |
| AC4 | Daily fixtures check exact sunshine, high and rain boundaries, same-day conjunctions and independent missing inputs. Browser editor adds a fourth condition. |
| AC5 | Controlled series checks all statistics, tied years, p90 of 4.2 and partial coverage. Browser shows 4/9, annual values and population deviation. |
| AC6 | The cross-year fixture yields two gloomy days continuously and one per month. Missing sunshine removes that occurrence. Zero daylight retains the run. |
| AC7 | Controlled scoring tests check mandatory precedence, weight reversal, tied ranks and unknown preferences. Browser shows near misses and rule contributions. |
| AC8 | Browser tests exercise automatic and forced layers, explicit bounds, Sanremo and Seborga. Controlled verification conflicts withhold only the affected town. |
| AC9 | Controlled list, detail, map and rule comparisons return −15 mm, then +15 mm with swapped roles. Losing the reference preserves the absolute 40 mm. |
| AC10 | Original CLI export agrees on 60,802 window and cell keys. Both windows have 30,284 ranked cells and 117 gaps. Reweighting and restarting cause zero weather attempts. |
| AC11 | See the [live measurement](#automatic-retrieval-cost) and [controlled recovery](#controlled-january-recovery). Browser tests cover decline, pause on relaunch and a complete HTTP retry through the simulated archive. |
| AC12 | Chromium saves, restores and edits personal work across changed defaults and mixed comparison methods. Isolated storage tests clear weather, reload saved records and check removal. |
| AC13 | Real study totals agree for both windows and methods, including all 2,148 towns sharing first rank under the nine-year means rule. Browser restores the 5,909 eligible towns. |
| AC14 | Matched-year fixtures switch each comparison independently and check gaps, strict equality and unknown mandatory evidence. Chromium changes reference and inspects paired wins. |
| AC15 | Controlled list and map tests compare 100/0 with 75/75 and retain both tied months. Partial and alternating failures are tested independently. Chromium restores the unresolved January tie and the December winner. |

### Map verification

On December 23, macOS Chromium 161 loaded a live OpenStreetMap raster tile
with HTTP 200, the loopback Referer, default browser identity and normal
caching. Attribution was visible at 390 and 1,280 px. The production build
bundled the MapLibre worker locally. The [provider settings](../../web/public/map.json)
hold the tile template and credit.

Automatic layers showed regions below zoom 6, cell centres from 6 to below
9 and towns from 9. At zoom 10 the coastal view showed 34 towns on 11 cells.
Sanremo and Seborga shared a 1.22-day mean at 2.032 and 5.242 km from their
cell centre. Only Sanremo had independent verification. A simulated tile
outage preserved the comparison and retry restored the map.

### Automatic retrieval cost

On December 23, one explicitly started request to
`https://meteo.tuks.cz/v1/archive` for `ecmwf_ifs:o1280:656:57` over
January 1–31, 2025 returned HTTP 200 in 0.290 s. The deflate body was
3,473 bytes on the wire and 19,083 bytes decoded. All 31 days were stored
in a temporary dataset in 0.317 s. This single sample fell within the
estimate of 1,395–4,100 bytes and 0.1–2.5 s.

The measured cost supported enabling P4 for one contiguous gap in the
opened cell, including reference needs. Multiple requests or uncertain
cost still require explicit start. Controlled tests confirmed that a
second town sharing the cell reused all 31 days.

### Controlled January recovery

The 25 min 31 s rehearsal on December 23 used temporary copies and simulated
January data. No bulk requests went to Tuks. With 31 days already present,
8,481,848 missing cell-days required 13,688 batches. After a pause, worker
reconstruction, three simulated HTTP 503 failures and explicit resume,
each request succeeded as many times as in the uninterrupted run.
Each copy had 16,963,758 unique cell and UTC date pairs across both months.
Two-way comparisons found no differences in values, units or provenance.
All December rows were preserved.

At `d961a7d` the planner independently reproduced the approved batches and
found zero gaps on the recovered copy in 20.59 s. Focused tests covered a
lost checkpoint after file replacement, retry limits, changed source
markers, cleared files and duplicate dates across different unit metadata.
