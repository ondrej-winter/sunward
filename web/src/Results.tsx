import { CoveragePlan, Transfer, openTown, type Estimate } from './Downloads'
import { GeographicMap } from './Map'
import { useEffect, useRef, useState } from 'react'
import { ArrowDownWideNarrow, ChevronLeft, ChevronRight, Search } from 'lucide-react'

import { Area, MissingTown, type Geography } from './Area'

import { DateEditor, datesQuery, initial, title, type Series, type Calendar } from './Dates'

import { configured, MeasureEditor, useRegistry, type Measure, type Registry } from './Measures'

import { Annual, standard, statisticLabel, type Statistic, type Summary } from './Statistics'

import { RuleEditor, Reasons, Months, type Choice, statuses, type Rule, type Assessment } from './Rules'

import { Reference, Comparison, type Place } from './Reference'

import { Detail } from './Detail'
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
  return (
    <table>
      <thead>
        <tr>
          <th>Metric rank</th>
          {rules.some((r) => r.importance !== 'mandatory') && <th>Preference rank</th>}
          <th>Town</th>
          <th>
            {page.calendar?.groups.length > 1 && series?.label + ' · '}
            {statisticLabel(stat, unit)} · {label} ({stat.method === 'frequency' ? '%' : unit})
          </th>
          <th>Coverage</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((town) => (
          <tr key={town.id} aria-selected={selected === town.id}>
            <td>{town.rank ?? '—'}</td>
            {rules.some((r) => r.importance !== 'mandatory') && (
              <td>
                {town.preference_rank ?? '—'}
                <small>
                  {(town.choice ?? town.assessment).score === null
                    ? 'Unscored'
                    : (town.choice ?? town.assessment).score?.toFixed(2) + '%'}
                </small>
              </td>
            )}
            <td>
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
            <td>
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
              {town.occurrences < years || !years ? (
                <small>{years ? 'Incomplete' : 'No complete stay'} · Unranked</small>
              ) : null}
            </td>
            <td>
              {town.occurrences}/{years} stays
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

import { Personal, initialMap, type Item } from './Personal'
interface Refresh {
  refreshCoverage: () => void
}

export function Results({ refreshCoverage }: Refresh) {
  const [state, restore] = useState<{ item?: Item; key: number }>({ key: 0 })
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
}: Refresh & { restored?: Item; open: (item?: Item) => void }) {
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
  const [area, setArea] = useState<{ countries: string[]; excluded: string[] } | undefined>(start?.area)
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
  function select(town: string) {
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
      <div className="toolbar">
        <div>
          <h1>{title(dates)} in Europe</h1>
          <p>
            ECMWF IFS historical estimates ·{' '}
            {dates.kind === 'fixed' ? 'Single stay' : dates.first + '–' + dates.last}
          </p>
        </div>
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
      <div className="controls">
        <Personal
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
        {!!rules.length && (
          <small>
            {rules.length} applied {rules.length === 1 ? 'rule' : 'rules'}
          </small>
        )}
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
        <Reference
          current={page?.reference}
          select={(id) => {
            setReference(id)
            setOffset(0)
          }}
        />
      </div>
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
      <div className="tools">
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
        <Transfer
          refresh={() => {
            setData(undefined)
            setOpened(undefined)
            retry((n) => n + 1)
            refreshCoverage()
          }}
        />
        {action?.error && <p role="alert">{action.error}</p>}
        {page && (
          <CoveragePlan
            opened={action?.estimate}
            key={page.result + selected + (action?.estimate?.token ?? '')}
            result={page.result}
            town={selected}
          />
        )}
      </div>
      <section aria-label="Search results">
        <div className="toolbar">
          <label>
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
        </div>
        {!active && <p aria-live="polite">Checking cached weather…</p>}
        {active?.error && (
          <p role="alert">
            {active.error}{' '}
            <button
              onClick={() => {
                setData(undefined)
                retry(attempt + 1)
              }}
            >
              Retry
            </button>{' '}
            <button
              onClick={() => {
                setArea({ countries: [], excluded: ['ES', 'FR'] })
                setBounds([])
                setOffset(0)
              }}
            >
              Reset search area
            </button>
          </p>
        )}
        {page && (
          <>
            {(!!rules.length || !!page.counts?.insufficient.towns) && (
              <div className="inputs">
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
            <small>Equal unrounded results share a cell rank. Tied towns appear by name, then ID.</small>
            <div className="toolbar">
              <p aria-live="polite">
                <strong>
                  {number(page.total)} {page.total === 1 ? 'town' : 'towns'}
                </strong>{' '}
                · {number(page.ranked)} of {number(page.cells)} study cells ranked
              </p>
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
            </div>
            {page.rows.length ? (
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
      <p className="credit">
        Towns from <a href="https://www.geonames.org/">GeoNames</a> ·{' '}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · Matched to ECMWF IFS cells
      </p>
    </>
  )
}
