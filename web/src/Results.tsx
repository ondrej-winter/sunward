import { WeatherDownloads, openTown, type Estimate } from './Downloads'
import { GeographicMap } from './Map'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowDownWideNarrow,
  ChevronLeft,
  ChevronRight,
  Search,
  SlidersHorizontal,
  ChevronDown,
  CircleCheck,
  Info,
  CircleDashed,
} from 'lucide-react'

import { Area, MissingTown, type Geography } from './Area'

import { DateEditor, datesQuery, initial, title, type Series, type Calendar } from './Dates'

import {
  configured,
  MeasureDefinition,
  MeasureEditor,
  useRegistry,
  type Measure,
  type Registry,
} from './Measures'

import { Annual, standard, statisticLabel, type Statistic, type Summary } from './Statistics'

import { RuleEditor, Reasons, Months, type Choice, statuses, type Rule, type Assessment } from './Rules'

import { Reference, Comparison, type Place } from './Reference'

import { Detail } from './Detail'
import { Personal, initialMap } from './Personal'
import { defaultExclusions, type SavedSearch } from './personalStorage'
export interface Town {
  choice: Choice | null
  delta: number | null
  assessment: Assessment
  preference_rank: number | null
  summary: Summary
  missing_dates: number
  missing_inputs: number
  latitude: number
  longitude: number
  id: string
  name: string
  country: string
  cell: string
  rank: number | null
  value: number | null
  days: number
  occurrences: number
  zero_daylight: number
}
export interface Page extends Geography {
  result: string
  reference: Place | null
  baseline: Summary | null
  calendar: Calendar
  counts: Record<string, { towns: number; cells: number }>
  total: number
  cells: number
  ranked: number
  rows: Town[]
}
const pageSize = 30
const number = (n: number) => n.toLocaleString('en-GB')

function TownTable({
  select,
  selected,
  page,
  rules,
  registry,
  rows,
  years,
  days,
  label,
  unit,
  stat,
  series,
}: {
  select: (id: string) => void
  selected: string
  page: Page
  rules: Rule[]
  registry?: Registry
  series?: Series
  stat: Statistic
  rows: Town[]
  years: number
  days: number
  label: string
  unit: string
}) {
  const preferences = rules.some((r) => r.importance !== 'mandatory')
  const metric =
    (page.calendar?.groups.length > 1 ? series?.label + ' · ' : '') +
    statisticLabel(stat, unit) +
    ' · ' +
    label +
    ' (' +
    (stat.method === 'frequency' ? '%' : unit) +
    ')'
  return (
    <table aria-label="Town rankings" className={preferences ? 'preferences' : undefined}>
      <thead>
        <tr>
          <th scope="col" className="rank">
            Metric rank
          </th>
          {preferences && (
            <th scope="col" className="score">
              Preference rank
            </th>
          )}
          <th scope="col">Town</th>
          <th scope="col" className="metric">
            {metric}
          </th>
          <th scope="col" className="availability">
            Coverage
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((town) => (
          <tr key={town.id} aria-selected={selected === town.id}>
            <td className="rank">
              <span title="Metric rank">{town.rank ?? '—'}</span>
            </td>
            {preferences && (
              <td className="score">
                <span className="compact-label">Preference rank </span>
                {town.preference_rank ?? '—'}
                <small>
                  {(town.choice ?? town.assessment).score === null
                    ? 'Unscored'
                    : (town.choice ?? town.assessment).score?.toFixed(2) + '%'}
                </small>
              </td>
            )}
            <td className="place">
              <button className="town" aria-label={'Inspect ' + town.name} onClick={() => select(town.id)}>
                {town.name}
              </button>{' '}
              <span className="country">{town.country}</span>
              <small>
                {town.latitude?.toFixed(3)}°, {town.longitude?.toFixed(3)}° · Cell{' '}
                {town.cell.split(':').slice(-2).join(' · ')}
              </small>
              {town.choice && registry && (
                <Months
                  choice={town.choice}
                  groups={page.calendar.groups}
                  rules={rules}
                  registry={registry}
                />
              )}
              {!town.choice && !!rules.length && registry && (
                <Reasons
                  series={series}
                  rules={rules}
                  registry={registry}
                  assessment={town.assessment}
                  years={years}
                />
              )}
            </td>
            <td className="metric">
              <span className="compact-label">{metric}</span>
              <span className="measure">
                {stat.method !== 'frequency' && unit === 'days' && town.value !== null && (
                  <meter
                    min={0}
                    max={Math.max(1, days / Math.max(1, years))}
                    value={town.value ?? 0}
                    aria-hidden
                  />
                )}
                {stat.method === 'frequency' && town.summary.hits !== null
                  ? town.summary.hits + '/' + town.summary.size + ' · ' + town.value?.toFixed(2) + '%'
                  : (town.value?.toFixed(2) ?? 'Unavailable')}
              </span>
              <div className="breakdown">
                {series && town.summary && <Annual summary={town.summary} series={series} unit={unit} />}
                {series && page.reference && page.baseline && (
                  <Comparison
                    series={series}
                    town={town.name}
                    reference={page.reference}
                    baseline={page.baseline}
                    summary={town.summary}
                    delta={town.delta}
                    unit={unit}
                    frequency={stat.method === 'frequency'}
                    higher={stat.higher}
                  />
                )}
              </div>
              {town.occurrences < years || !years ? (
                <small>{years ? 'Incomplete' : 'No complete stay'} · Unranked</small>
              ) : null}
            </td>
            <td className="availability">
              <span>
                {years && town.occurrences === years ? <CircleCheck size={16} /> : <CircleDashed size={16} />}
                {town.occurrences}/{years} stays
              </span>
              <small>
                {town.days}/{days} days
              </small>
              {!!town.missing_dates && <small>{town.missing_dates} missing dates</small>}
              {!!town.missing_inputs && <small>{town.missing_inputs} days missing inputs</small>}
              {!!town.zero_daylight && <small>{town.zero_daylight} days with zero daylight</small>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

interface Refresh {
  refreshCoverage: () => void
}

export function Results({ refreshCoverage }: Refresh) {
  const [state, restore] = useState<{ item?: SavedSearch; key: number }>({ key: 0 })
  return (
    <ExplorerSearch
      refreshCoverage={refreshCoverage}
      key={state.key}
      restored={state.item}
      open={(item) => restore({ item, key: state.key + 1 })}
    />
  )
}

function ExplorerSearch({
  restored,
  open,
  refreshCoverage,
}: Refresh & { restored?: SavedSearch; open: (item?: SavedSearch) => void }) {
  const [settingsOpen, setSettingsOpen] = useState(false)
  const start = restored?.payload
  const [view, setView] = useState(start?.view ?? initialMap)
  const [selected, setSelected] = useState(start?.selected ?? '')
  const [dates, setDates] = useState(start?.dates ?? initial)
  const [bounds, setBounds] = useState<number[]>(start?.area.bounds ?? [])
  const [part, setPart] = useState(start?.part ?? 0)
  const years = 2026 - Number(dates.first)
  const [reference, setReference] = useState(start?.reference ?? '3167777')
  const [rules, setRules] = useState<Rule[]>(start?.rules ?? [])
  const [category, setCategory] = useState(start?.category ?? 'eligible')
  const [name, setName] = useState(start?.name ?? '')
  const [sort, setSort] = useState(start?.sort ?? 'rank')
  const [offset, setOffset] = useState(0)
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<{ query: string; result?: Page; error?: string }>()
  const [area, setArea] = useState(() => {
    const excluded = start?.area.excluded ?? defaultExclusions()
    return excluded && { countries: start?.area.countries ?? [], excluded }
  })
  const { registry, failed, reload } = useRegistry()
  const [stat, setStat] = useState(start?.display.statistic ?? standard)
  const [measure, setMeasure] = useState<Measure | undefined>(start?.display.measure)
  const current = measure ?? (registry && configured(registry, 'pleasant_winter_days'))
  const definition = current && registry?.definitions[current.key]
  const params = datesQuery(dates)
  params.set('reference', reference)
  params.set('rules', JSON.stringify(rules))
  params.set('category', category)
  params.set('stat', JSON.stringify(stat))
  if (measure) params.set('measure', JSON.stringify(measure))
  for (const [k, v] of Object.entries({ name, sort, offset, limit: pageSize, part })) params.set(k, String(v))
  bounds.forEach((n) => params.append('bounds', String(n)))
  area?.countries.forEach((code) => params.append('country', code))
  if (area) (area.excluded.length ? area.excluded : ['']).forEach((code) => params.append('exclude', code))
  // Snapshot defaults on the first successful response. Changing preferences
  // should affect only the next search, even after sorting or paging this one.
  const exclusions = useRef<string[] | undefined>(undefined)
  const query = params.toString()
  useEffect(() => {
    const controller = new AbortController()
    async function read() {
      try {
        const values = new URLSearchParams(query)
        const filters: Record<string, string | string[]> = Object.fromEntries(values)
        for (const key of ['country', 'exclude', 'month', 'bounds']) {
          if (values.has(key)) filters[key] = values.getAll(key)
        }
        if (!filters.exclude && exclusions.current) filters.exclude = exclusions.current
        const response = await fetch('/api/results', {
          signal: controller.signal,
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(filters),
        })
        const result = await response.json()
        if (!response.ok)
          throw Error(
            typeof result.detail === 'string' ? result.detail : 'Check the search settings and retry.',
          )
        if (!controller.signal.aborted) exclusions.current ??= result.excluded
        if (!controller.signal.aborted) setData({ query, result })
      } catch (err) {
        if (!controller.signal.aborted)
          setData({ query, error: err instanceof Error ? err.message : 'Search failed' })
      }
    }
    void read()
    return () => controller.abort()
  }, [query, attempt])
  const active = data?.query === query ? data : undefined
  const page = active?.result
  const series = page?.calendar?.groups[part]
  const [opened, setOpened] = useState<{
    result: string
    town: string
    estimate?: Estimate
    error?: string
  }>()
  const focusDetail = useRef(false)
  const returnFocus = useRef<HTMLElement | null>(null)
  function select(town: string) {
    if (town && document.activeElement instanceof HTMLElement && !document.activeElement.closest('.detail'))
      returnFocus.current = document.activeElement
    if (!town) {
      const trigger = returnFocus.current
      if (trigger?.isConnected) trigger.focus()
      else document.querySelector<HTMLInputElement>('.town-search input')?.focus()
    }
    focusDetail.current = Boolean(town)
    setSelected(town)
    setOpened(undefined)
    if (!town || !page) return
    const result = page.result
    void openTown(result, town)
      .then((estimate) => setOpened({ result, town, estimate }))
      .catch((e) => setOpened({ result, town, error: String(e) }))
  }
  const action = opened && opened.result === page?.result && opened.town === selected ? opened : undefined
  return (
    <>
      <div className="hero">
        <h1>{title(dates)} in Europe</h1>
        <p>
          ECMWF IFS historical estimates ·{' '}
          {dates.kind === 'fixed' ? 'Single stay' : dates.first + '–' + dates.last}
        </p>
        {dates.kind !== 'fixed' && (
          <div className="switch" role="group" aria-label="Observation window">
            {[9, 5].map((n) => (
              <button
                key={n}
                aria-pressed={years === n && dates.last === '2025'}
                onClick={() => {
                  setOffset(0)
                  setCategory('eligible')
                  setDates({ ...dates, first: String(2026 - n), last: '2025' })
                }}
              >
                {2026 - n}–2025
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="workspace">
        <aside>
          <section className="settings">
            <h2>
              <SlidersHorizontal size={18} />
              Search settings
            </h2>
            <button
              className="settings-toggle"
              aria-controls="settings"
              aria-expanded={settingsOpen}
              onClick={() => setSettingsOpen(!settingsOpen)}
            >
              <SlidersHorizontal size={18} /> Search settings <ChevronDown size={17} />
            </button>
            <div className="controls" id="settings">
              <DateEditor
                key={JSON.stringify(dates)}
                current={dates}
                apply={(value) => {
                  setDates(value)
                  setCategory('eligible')
                  setPart(0)
                  setOffset(0)
                }}
              />
              {failed && <button onClick={reload}>Reload weather measures</button>}
              {current && registry && (
                <MeasureEditor
                  registry={registry}
                  current={current}
                  stat={stat}
                  apply={(m, s) => {
                    setOffset(0)
                    setMeasure(m)
                    setStat(s)
                  }}
                />
              )}
              {registry && (
                <RuleEditor
                  rules={rules}
                  registry={registry}
                  apply={(next) => {
                    setRules(next)
                    setCategory('eligible')
                    setOffset(0)
                    setSort(next.some((r) => r.importance !== 'mandatory') ? 'preference' : 'rank')
                  }}
                />
              )}
              <Reference
                current={page?.reference}
                select={(id) => {
                  setReference(id)
                  setOffset(0)
                }}
              />
              {page?.catalogue && (
                <Area
                  page={page}
                  countries={area?.countries ?? []}
                  onApply={(countries, excluded) => {
                    setOffset(0)
                    setArea({ countries, excluded })
                  }}
                />
              )}
              <Personal
                registry={registry}
                restored={restored}
                open={open}
                selected={selected}
                select={select}
                snapshot={
                  page &&
                  current && {
                    version: 1,
                    scoring: 'binary-1-2-3-4-v1',
                    view,
                    selected,
                    area: { countries: area?.countries ?? [], excluded: page.excluded, bounds },
                    dates,
                    part,
                    reference,
                    rules,
                    display: { measure: current, statistic: stat },
                    category,
                    name,
                    sort,
                    source: page.catalogue,
                  }
                }
              />
            </div>
          </section>
          <WeatherDownloads
            result={page?.result}
            town={selected}
            opened={action?.estimate}
            refresh={() => {
              setData(undefined)
              setOpened(undefined)
              retry((n) => n + 1)
              refreshCoverage()
            }}
          />
          {action?.error && <p role="alert">{action.error}</p>}
        </aside>
        <div className="exploration">
          {registry && current && <MeasureDefinition current={current} registry={registry} />}
          {!!bounds.length && (
            <div className="inputs">
              Applied bounds · {bounds.map((n) => n.toFixed(3)).join(', ')}
              <button
                onClick={() => {
                  setBounds([])
                  setOffset(0)
                }}
              >
                Clear bounds
              </button>
            </div>
          )}

          <section className="rankings" aria-label="Search results">
            <div className="tools">
              <div className="results-heading">
                <h2>Town rankings</h2>
                <div aria-live="polite">
                  {page && (
                    <p>
                      <strong>
                        {number(page.total)} {page.total === 1 ? 'town' : 'towns'}
                      </strong>{' '}
                      · {number(page.ranked)} of {number(page.cells)} study cells ranked
                    </p>
                  )}
                  {!active && <p>Checking cached weather…</p>}
                </div>
              </div>
              <GeographicMap
                options={view}
                configureView={setView}
                page={page}
                name={name}
                category={category}
                selected={selected}
                select={select}
                apply={(b) => {
                  setBounds(b)
                  setOffset(0)
                }}
                refresh={() => {
                  setData(undefined)
                  retry(attempt + 1)
                }}
                label={
                  statisticLabel(stat, definition?.unit ?? 'days') +
                  ' · ' +
                  (definition?.label ?? 'Pleasant winter days')
                }
                preferences={rules.some((r) => r.importance !== 'mandatory')}
                higher={stat.higher}
                unit={stat.method === 'frequency' ? '%' : (definition?.unit ?? 'days')}
              />
              {selected && page && registry && (
                <Detail
                  key={selected + page.result}
                  onReady={(panel) => {
                    if (focusDetail.current) panel.focus()
                    focusDetail.current = false
                  }}
                  page={page}
                  id={selected}
                  select={select}
                  registry={registry}
                  rules={rules}
                  refresh={() => {
                    setData(undefined)
                    retry(attempt + 1)
                  }}
                />
              )}
            </div>
            <div className="result-controls">
              <label className="town-search">
                <Search size={17} aria-hidden />
                <input
                  type="search"
                  aria-label="Find a town"
                  placeholder="Find a town"
                  value={name}
                  onChange={(event) => {
                    setOffset(0)
                    setName(event.target.value)
                  }}
                />
              </label>
              {(page?.calendar?.groups.length ?? 0) > 1 && (
                <label>
                  Sort month
                  <select
                    value={part}
                    onChange={(e) => {
                      setPart(Number(e.target.value))
                      setOffset(0)
                    }}
                  >
                    {page?.calendar.groups.map((g, i) => (
                      <option value={i} key={g.label}>
                        {g.label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                <ArrowDownWideNarrow size={17} aria-hidden />
                <select
                  aria-label="Sort results"
                  value={sort}
                  onChange={(event) => {
                    setOffset(0)
                    setSort(event.target.value)
                  }}
                >
                  {rules.some((r) => r.importance !== 'mandatory') && (
                    <option value="preference">Preference score</option>
                  )}
                  <option value="rank">{stat.higher ? 'Highest first' : 'Lowest first'}</option>
                  <option value="name">Town name</option>
                </select>
              </label>

              {page && (
                <div className="paging">
                  <span>
                    {page.total ? number(offset + 1) : 0}–{number(offset + page.rows.length)}
                  </span>
                  <button
                    aria-label="Previous page"
                    disabled={!offset}
                    onClick={() => setOffset(offset - pageSize)}
                  >
                    <ChevronLeft size={17} />
                  </button>
                  <button
                    aria-label="Next page"
                    disabled={offset + pageSize >= page.total}
                    onClick={() => setOffset(offset + pageSize)}
                  >
                    <ChevronRight size={17} />
                  </button>
                </div>
              )}
            </div>
            <small className="retrieval">
              <Info size={15} />
              Opening a town may fetch one missing cell for one month. Other gaps need approval. Restoring a
              search never downloads weather.
            </small>
            {!active && (
              <div className="pending-results" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
            )}
            {active?.error && (
              <div role="alert" className="search-error">
                <span>{active.error}</span>
                <button
                  onClick={() => {
                    setData(undefined)
                    retry(attempt + 1)
                  }}
                >
                  Retry
                </button>
                <button
                  onClick={() => {
                    setArea({ countries: [], excluded: ['ES', 'FR'] })
                    setBounds([])
                    setOffset(0)
                  }}
                >
                  Reset search area
                </button>
              </div>
            )}
            {page && (
              <>
                {(!!rules.length || !!page.counts?.insufficient.towns) && (
                  <div className="inputs groups">
                    {Object.entries(statuses).map(([key, label]) => (
                      <button
                        key={key}
                        aria-pressed={category === key}
                        onClick={() => {
                          setCategory(key)
                          setOffset(0)
                        }}
                      >
                        {label} · {number(page.counts[key].towns)} ({number(page.counts[key].cells)} cells)
                      </button>
                    ))}
                  </div>
                )}

                {page.rows.length ? (
                  <>
                    <TownTable
                      selected={selected}
                      select={select}
                      page={page}
                      rules={rules}
                      registry={registry}
                      stat={stat}
                      series={series}
                      label={definition?.label ?? 'Pleasant winter days'}
                      unit={definition?.unit ?? 'days'}
                      rows={page.rows}
                      years={series?.periods.length ?? years}
                      days={series?.days ?? years * 31}
                    />
                    <small className="ties">
                      Equal unrounded results share a cell rank. Tied towns appear by name, then ID.
                    </small>
                  </>
                ) : rules.length ? (
                  <p>
                    {name.trim()
                      ? 'No matching town in this group. Check the other groups or change the search.'
                      : category === 'eligible'
                        ? 'No towns meet all requirements.'
                        : 'No towns in this group.'}
                  </p>
                ) : name.trim() ? (
                  <MissingTown select={select} key={name} name={name} />
                ) : (
                  <p>No towns in the applied search area.</p>
                )}
              </>
            )}
          </section>
        </div>
      </div>
      <p className="credit">
        Towns from <a href="https://www.geonames.org/">GeoNames</a> ·{' '}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · Matched to ECMWF IFS cells
      </p>
    </>
  )
}
