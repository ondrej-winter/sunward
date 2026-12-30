# B · Interactive climate explorer MVP

**SUNWARD-SPEC-003 · Accepted revision 1 · 2026-12-22**

I want to start with the weather I like, find European towns, see how
often they met my criteria, compare them with a familiar place and save
the search.

The owner confirmed the MVP and decisions P1–P4 on December 22. Revision 1
supersedes draft 1 and clarifies best-month selection, year-by-year reference
comparisons and incomplete evidence. [C · Full product](interactive-climate-explorer-full-spec.md)
extends B. The [acceptance record](#acceptance-record) covers browser and
offline checks completed on December 23, 2026.

## Hosted operating model · 2026-12-28

The deployed web app is now the primary way to use Sunward. For hosted
use, this section updates R1, R13, R16 and the Mac-only scope below.
The local launcher remains available. Revision 1 and its acceptance
evidence cover that launcher.

- **Server.** One Compose project runs the explorer and Open-Meteo.
  The server analyses weather and keeps the catalogue, weather cache and
  download checkpoint. Docker DNS routes IFS requests internally. The Tuks
  source identity preserves cache and checkpoint reuse.
- **Catalogue.** First startup downloads GeoNames allCountries. Later
  starts reuse it until the operator runs `sunward catalogue refresh`.
  Weather retrieval and recovery remain separate under R14 and R15.
- **Browser.** Anyone with access to the address can view shared results
  and control downloads without signing in. Each profile saves favourites,
  named searches and preferences in `localStorage` for that origin.
  The browser fetches map tiles directly.
- **Outages.** The server must be reachable. If only the archive or map
  fails, keep existing observations and personal work accessible.

Check the [hosted deployment](../../DEPLOY.md) without signing in. Open
a town for one missing month and save a favourite. Replace the container
with its data volume attached. Reload in the same profile and verify the
favourite and unchanged coverage with no repeat transfer. A fresh profile
should see the same weather and an empty personal list. Verify that the
server rejects a mismatched Host and rejects writes with a missing or
incorrect Origin.

## A December search

> In Europe excluding France and Spain, where did December have at least
> two pleasant winter days in at least half the years? Prefer more sunshine
> than Sanremo and less rain. Show me how bad the worst year was.

Inspect eligible towns and near misses on the map for 2017–2025, then
compare 2021–2025. Open a town to see passing years, reasons for its rank
and neighbours sharing its weather. Save the search and favourite the
town. Show the extra download before I commit to adding January.
Compare months separately or group them for one continuous stay.

A December passes with at least two pleasant days. A town needs at least
five passing Decembers out of nine, or three out of five. Only then can
extra sunshine and lower rainfall improve its rank. By default compare
mean December sunshine hours and mean December precipitation totals with
Sanremo. For either preference I can instead count how often the town
beat Sanremo in the same December.

## Operating model

**R1 — Launch and connectivity.** One action on the Mac starts the local
Python app and opens its browser interface. Analyse weather locally without
requiring the user to manage a separate service. The map and uncached
weather need internet access.
Identify each outage separately, offer retry and keep cached searches,
lists, details and saved work usable. Never show stale results as new.

**R2 — Geographic map.** Use an external online map, preferably a free
OpenStreetMap-based service. Show attribution, use ordinary browser caching
and follow the provider's interactive-use and caching terms. Exclude local
and self-hosted basemaps, tile prefetch and offline packs. Keep the map
provider replaceable independently of weather data.

**AC1 → R1, R2.** Launch from a stopped app. In the browser, verify the
external map requests and attribution. Block the map host and compare two
cached towns. Restore it, block Tuks and request an uncached month. Verify
the map still works, the gap is labelled and retry works after reconnection.

## Search area and dates

**R3 — Towns and area.** Search by name and distinguish namesakes by
country and location. Keep stable GeoNames IDs. Search all supported
European countries, selected countries or an explicitly applied viewport.
Preserve saved exclusions and per-search overrides.

- **Current scope (2026-12-25).** Start with all supported countries,
  including France and Spain. Build the [CLI catalogue](../../README.md#build-the-european-catalogue)
  from GeoNames `allCountries.zip` and `countryInfo.txt` independently of
  weather downloads and saved preferences. Keep every European class `P`
  record regardless of population, including neighbourhoods and historical
  places. Store class `A` separately for administrative lookup. Keep feature
  codes and administrative codes 1–4 for both. Match towns to native IFS
  centres within 9 km inclusive.
- **December replay.** Retain the original `cities500.zip`, country
  exclusions and 25 km cutoff. See the [dated GeoNames catalogue and matching rules](european-climate-explorer-follow-on.md#matching-rules-for-a-selected-shortlist).

Exclude towns before grouping by native IFS cell. Keep a cross-border cell
if any remaining town uses it. Flag towns outside catalogue or archive
coverage. Record catalogue version, attribution, archive bounds and cutoff
so the search area can be reproduced.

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

Show thresholds, units and whether comparisons include equality. Evaluate
before rounding. Combined daily conditions must hold on the same UTC day.
Evaluate monthly totals over the month. Give each measure an identity,
inputs, unit, aggregation and coverage rule so adding measures preserves
saved definitions.

**R6 — Reliability per criterion.** For each measure choose the mean,
median, best, worst, percentile or fraction of complete occurrences
meeting a target. Set the favourable
direction. Weight complete occurrences equally. Show annual values, all
tied extreme years, population standard deviation and sample size. Report
historical frequencies as counts and percentages of observed periods.
Make clear they cannot predict future weather.

Apply the [gloomy spell rules](european-climate-explorer-follow-on.md#year-to-year-reliability)
to each continuous stay. Runs can cross New Year within a stay and reset
at its boundaries. Show the independent sunshine sample and longest run.

**R7 — Coverage.** For each measure show valid versus expected days and
complete versus expected occurrences. Distinguish missing dates, missing
inputs, zero daylight and measured zero. Show denominators for partial
summaries. If no occurrence qualifies, mark the measure unavailable.
Incomplete evidence cannot earn a pass or rank for any criterion that
needs it. Keep unrelated criteria usable.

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
expectations, reliability and reference differences. Make each criterion
mandatory or give it low, medium, high or critical importance. Even
critical preferences affect only rank. Show matches, optional near misses
with failed rules, and insufficient data separately. Show an empty result
when none qualify. Never silently relax rules or drop missing preferences.

Evaluate every mandatory rule independently for the same stay.

| Mandatory evidence | Stay outcome |
| --- | --- |
| Any known failure, even with other unknowns | Near miss |
| No failure but at least one unknown | Insufficient data |
| All pass | Eligible. Incomplete preference evidence withholds the preference score and rank. |

Evaluate separate months over their own occurrences in each window.
A month with no complete occurrence is unavailable. Show every passing
month and each month's failures and gaps. One pass qualifies the town.
Without a pass, report insufficient data if any month could still qualify.
Otherwise report a near miss.

**R9 — Explain the order.** Show each rule's value, target, result, weight
and contribution. Explain totals and ties. Reuse observations when weights
or thresholds change. Distinguish cell ranks from counts of towns sharing
them. Allow sorting by one measure without changing preference ranks.
For multiple months, name the month driving a direct sort or map layer.

Rank by the best qualifying month and show every month tied for best.
Never combine contributions across months.

- For each unresolved month that could qualify, treat unknown preferences
  as met solely to calculate its maximum possible score.
- If that maximum could beat the best complete score, or no qualifying
  month has a complete score, keep eligibility and known monthly results
  but withhold the overall score and preference rank.
- A known 100 retains its rank. Flag unresolved months that could tie it.
  Without preferences, show all qualifying months and name no best month.

**AC7 → R8, R9.** Give a town every preference and one failed mandatory
rule. Verify it can appear only as a near miss. Hide misses and check the
remaining totals. For two eligible towns matching opposite preferences,
swap their importance and check the order reverses with unchanged eligibility.
Remove one preference input and check the affected town stays eligible
without a score. Verify equal scores tie and a search with no preferences
still returns eligible towns. Check arithmetic against P3.

## Explore and compare

**R10 — Linked map and list.** As zoom increases, switch from regional
heatmap to native O1280 cells to town markers. Allow manual layer selection
and return to automatic mode. Keep search, selection and ranked list in
sync. For score, metric or reference difference, show a legend with units,
direction, eligibility and gaps. Explain colours in text.

Explain heatmap aggregation and show the contributing cell count. Count
each cell once. Avoid implying continuous observations in unsampled areas.
Identify shared cells and keep individual towns selectable.

**R11 — One reference.** Default to Sanremo, Italy. Allow any supported
town, even outside the area or failing a requirement. Compare selected
towns side by side with the reference on identical dates, definitions and
units. Show raw values, signed differences (candidate minus reference)
and favourable direction. Support relative criteria and map colouring.
Missing reference coverage leaves absolute results intact. Mark affected
differences and rules unknown.

Choose a method per relative requirement or preference. Use the same
period measure on each side.

- **Difference of means (default).** Apply the rule to the candidate
  mean minus the reference mean across the window.
- **Frequency of wins.** Pair identical UTC stay dates. Test each signed
  difference, then compare the winning fraction with the frequency target.
  Show wins, paired sample and expected occurrences. Equality fails strict
  comparisons. Each rule counts wins independently, even in different years.

Both methods require complete evidence on both sides for every expected
occurrence before deciding a rule. Show partial pairs separately. Never
compare averages from different years.

**R12 — Town detail.** From map or list, open weather summary, score
breakdown, variability, reference comparison and data quality. Include
pleasant days, sunshine, temperature and rain. Label model estimates.
Show model, nominal resolution, revision, dates, coverage, town and cell
coordinates, distance to centre, shared towns and matching or verification
warnings.

Allow results from cached native cells. Distinguish predicted matches from
independent checks at town coordinates and show dates verified. Withhold
known mismatches until resolved. Keep other towns in the cell visible.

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

**R13 — Reuse before retrieval.** Check the persistent weather cache before
requesting missing observations from the Tuks Open-Meteo archive. Match
dataset, endpoint, model, archive revision, location or cell ID, coordinates
and UTC dates. Separate incompatible observations and deduplicate shared
cells. A fully cached repeat search makes zero weather requests, even after
relaunch. Map requests are separate.

**R14 — Control traffic.** Automate only gaps within the validated P4 limit.
Otherwise show scope, cached and missing coverage, estimated requests,
transfer and duration, including assumptions or uncertainty. Require explicit
start for that scope. Declining preserves cached results. Panning, zooming
and background restoration must never start bulk imports.

**R15 — Recoverable background work.** Keep exploration usable during
downloads. Show progress, failures and gaps. Support pause, resume and
interruption recovery. Save validated observations incrementally, bound
retries and skip completed work on restart. Refresh affected results
without returning to an earlier search.

**R16 — Personal workspace.** Save favourites by town ID, named searches
and preferences in the current browser profile. Clearing site data removes
them. Clearing weather preserves them. Allow edits and removal. Show save
failures and keep prior items usable.

Save applied geography and exclusions, dates, windows, thresholds, criteria,
weights, reference and view choices. Preserve month grouping, each relative
rule's method and frequency target, measure definitions and scoring semantics.
Keep source and catalogue identities. On reopening, restore the query and
disclose changed data or unavailable inputs.

**AC10 → R3, R9, R10, R13.** Replay the [December study](european-climate-explorer-follow-on.md#december-reliability-x2)
with a weather request counter and no initial requirements or preferences.
Use December 16, 2026 GeoNames Europe inputs excluding FR and ES, the
25 km cutoff and IFS dataset `ifs-europe-no-fr-es-december` at revision
`tuks-ifs-observed-2026-12-17`.

- Expect 77,099 towns, 30,401 cells and 8,481,879 cell-days for 2017–2025.
  Sort by mean pleasant winter days and reconcile with the CLI export.
- Both windows should rank 30,284 cells and leave 117 with undefined
  fractions. Expect Sanremo to total 11 pleasant days over nine Decembers
  and six over the last five.
- Run AC13, relaunch and reweight preferences. Expect zero weather requests
  throughout. A different archive revision must report separate coverage.

**AC11 → R13, R14, R15.** Measure transfer and latency for one uncached
town-month before enabling P4. Then use a controlled archive.

1. Start with AC10's December data and no January data. Open a study town
   for January 2025. Only its 31 cell-days should download automatically.
2. Add January separately across the study for 2017–2025. Expect 8,481,848
   missing cell-days (30,401 × 9 × 31 minus 31). Decline and verify zero
   bulk requests.
3. Start explicitly. Browse cached results, pause, interrupt and resume.
   Simulate a failed batch. Check visible gaps, bounded retries and the
   same final unique rows as a clean run.
4. Try two missing months for one town, then an unknown request size.
   Both require an estimate and explicit start. Panning, zooming and
   restoring a saved search must start no bulk work.

**AC12 → R16.** Save the example search and a favourite. Change defaults
and relaunch. Check the saved settings persist. Clear weather in a test
workspace and reopen both items. Verify visible gaps and intact personal
data. Edit and remove each item and check persistence after relaunch.
Repeat with separate months and mixed comparison methods. With unchanged
observations, verify grouping, target frequency, winning months and scores.

**AC13 → R5–R9, R11, R13.** Apply the example requirement to AC10.
Count each native cell and each mapped town once in separate totals.
Sanremo passes in four of nine and two of five Decembers. It fails both
windows and remains the reference.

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

**P1 · R4, R8–R9** — Evaluate months separately in one list unless grouped
as a continuous stay. Any pass qualifies a town. Rank by its best passing
month. Label cross-year stays by end year. Skip years with nonexistent
recurring February 29 endpoints and show which years were skipped.
February 29 occurs twice in 2017–2025.

**P2 · R6** — Interpolate linearly at index `(n − 1) × p/100` in ascending
data. AC5's 90th percentile is 4.2.

**P3 · R8–R9** — Weight low, medium, high and critical preferences 1, 2,
3 and 4 respectively. Award full weight for a pass and zero for failure.

**Score = 100 × earned weight / total configured preference weight.**

Meeting only the high of two preferences (high and low) earns 75. Omit
the score without preferences. Tie on unrounded values, then order by
name and ID. A known mandatory failure takes precedence over unknowns.
Keep those unknowns visible.

**P4 · R14** — When the user opens a town, limit automatic retrieval to
missing days in its cell within one calendar month of one year. Include
reference gaps in that limit.
Estimate larger or uncertain work and require explicit start. Review
measured traffic and latency before enabling automatic retrieval.

Provider and zoom boundaries remain implementation choices. Verify current
terms, including the [OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/)
for its public raster tiles. Validate layer transitions against the December
study before fixing zoom defaults.

Revision 1 covers personal historical research on the Mac. The hosted
update above extends access. Forecasting, a public multi-user service and
a preloaded Europe-wide weather archive remain outside B. The CLI stays
independent. Advanced scoring, geography, sources, investigation and
collections belong to C.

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

## Interface and diagnostics checks · 2026-12-24

The local reviews used Python 3.13.15 and the original SQLite workspace.
Git revision `bf60f43` retains both module inventories and full results.

| Review | Evidence |
| --- | --- |
| Interfaces (baseline `bc15ac4`) | Reviewed 47 modules, changed 22. The gate passed 241 tests at 95.84% coverage. Of 19 December browser checks, 18 passed initially. January decline timed out during concurrent replay and passed alone in 53.7 s with unchanged timeouts. |
| Diagnostics (`e0f681b` through `84242ef`) | 252 tests passed at 96.12% coverage. Seven offline replay checks recorded 340 searches, 334 snapshot hits, six rebuilds and four weather scans. The first search took 10,668 ms and its repeat 9 ms. |
| Recovery (baseline `01817c4`) | 264 tests passed at 96.17% coverage. Fixtures rejected overlapping batches and stale checkpoint changes. All eight controlled Chromium checks and seven offline December checks passed. Capture covered separate failure causes, retry counts and redaction. |

On one Mac, median worker setup time for the same paused job fell from 11.437 s
to 8.961 s across three serial reads per version. Each fresh worker recovered
946,740 written and 6,592,708 remaining cell-days with diagnostics off and
no transfer. The reviews did not repeat the full January rehearsal, access
the live archive or verify a deployment.
