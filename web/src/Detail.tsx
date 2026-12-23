import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import type { Page, Town } from './Results'
import type { Measure, Registry } from './Measures'
import { Annual, LongestRun, statisticLabel, type Statistic } from './Statistics'
import { Comparison, type Place } from './Reference'
import { Months, Reasons, type Rule } from './Rules'

interface Evidence {
  town: Place & { distance: number | null; cell: string }
  centre: number[] | null
  check: { returned: string[]; dates: string[][] } | null
  weather: Record<string, { measure: Measure; stat: Statistic; reading: Town }>
  result: Town | null
  revision: string
  source: string
  shared: Place[]
}

export function Detail({
  page,
  id,
  select,
  registry,
  rules,
  refresh,
}: {
  page: Page
  id: string
  select: (id: string) => void
  registry: Registry
  rules: Rule[]
  refresh: () => void
}) {
  const [detail, setDetail] = useState<Evidence>()
  const [error, setError] = useState('')
  const panel = useRef<HTMLElement>(null)
  const series = page.calendar.groups[page.calendar.part]
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setDetail(undefined)
    fetch('/api/details/' + page.result + '/' + encodeURIComponent(id), { signal: controller.signal })
      .then(async (r) => {
        const data = await r.json()
        if (!r.ok) throw Error(data.detail)
        return data
      })
      .then((data) => {
        if (!controller.signal.aborted) setDetail(data)
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(String(e))
      })
    return () => controller.abort()
  }, [page.result, id])
  useEffect(() => {
    if (detail) panel.current?.focus()
  }, [detail])
  if (error)
    return (
      <p role="alert">
        {error} <button onClick={refresh}>Refresh results</button>
        <button onClick={() => select('')}>Close</button>
      </p>
    )
  if (!detail) return <p>Reading local town evidence…</p>
  const { town, centre, check, result, weather } = detail
  const assessment = result?.choice ?? result?.assessment
  return (
    <section
      className="detail"
      aria-label="Town detail"
      ref={panel}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === 'Escape') select('')
      }}
    >
      <div className="toolbar">
        <h2>
          {town.name}, {town.country}
        </h2>
        <button onClick={() => select('')} aria-label="Close detail">
          <X size={18} />
        </button>
      </div>
      <p>
        GeoNames {town.id} · {town.latitude}°, {town.longitude}°
      </p>
      <p>ECMWF IFS model estimates · nominal 9 km · {detail.revision}</p>
      <small>{detail.source}</small>
      {centre && (
        <p>
          Cell {town.cell} · centre {centre[0].toFixed(5)}°, {centre[1].toFixed(5)}° ·{' '}
          {town.distance?.toFixed(3)} km away
        </p>
      )}
      {town.status !== 'matched' ? (
        <p role="alert">
          Weather withheld · {town.status.replaceAll('_', ' ')}. Returned cells {check?.returned.join(', ')}.
        </p>
      ) : check?.dates.length ? (
        <p>
          Independently verified at town coordinates for{' '}
          {check.dates.map((pair) => pair.join(' – ')).join(', ')} UTC only. Predicted match for other dates.
        </p>
      ) : (
        <p>Predicted match · No complete independent town check.</p>
      )}
      {!!detail.shared.length && (
        <details open>
          <summary>Shared cell · {detail.shared.length} other towns</summary>
          <div className="inputs">
            {detail.shared.map((t) => (
              <button key={t.id} onClick={() => select(t.id)}>
                {t.name}, {t.country}
              </button>
            ))}
          </div>
        </details>
      )}
      {result && assessment && (
        <>
          <p>
            {assessment.status.replaceAll('_', ' ')}
            {assessment.score !== null &&
              ' · ' + assessment.score.toFixed(2) + '% · preference rank ' + result.preference_rank}
          </p>
          {result.choice ? (
            <Months choice={result.choice} groups={page.calendar.groups} rules={rules} registry={registry} />
          ) : (
            !!rules.length && (
              <Reasons
                assessment={result.assessment}
                rules={rules}
                registry={registry}
                years={series.periods.length}
                series={series}
              />
            )
          )}
        </>
      )}
      <details>
        <summary>
          {series.label} · {series.periods.length} stays in UTC
        </summary>
        {series.periods.map((p) => (
          <small key={p.start}>
            {p.start} – {p.end}
          </small>
        ))}
      </details>
      <div className="weather">
        {Object.entries(weather).map(([k, { measure, stat, reading: r }]) => {
          const { label, unit } = registry.definitions[measure.key]
          return (
            <article key={k}>
              <strong>{label}</strong>
              <p>
                {statisticLabel(stat, unit)} ·{' '}
                {r.value === null
                  ? 'Unavailable'
                  : r.value.toFixed(2) + ' ' + (stat.method === 'frequency' ? '%' : unit)}
              </p>
              <small>
                {measure.conditions
                  .map((c) => c.field + ' ' + c.operator + ' ' + c.threshold + registry.fields[c.field])
                  .join(', ')}
              </small>
              <small>
                {r.occurrences}/{series.periods.length} stays · {r.days}/{series.days} valid days
              </small>
              <small>
                {r.missing_dates} missing dates · {r.missing_inputs} missing inputs · {r.zero_daylight} zero
                daylight
              </small>
              {measure.key === 'gloomy_run' && <LongestRun annual={r.summary.annual} />}
              <Annual series={series} summary={r.summary} unit={unit} />
              {k === '0' && result && page.reference && page.baseline && (
                <Comparison
                  series={series}
                  town={town.name}
                  reference={page.reference}
                  baseline={page.baseline}
                  summary={r.summary}
                  delta={result.delta}
                  unit={unit}
                  frequency={stat.method === 'frequency'}
                  higher={stat.higher}
                />
              )}
            </article>
          )
        })}
      </div>
    </section>
  )
}
