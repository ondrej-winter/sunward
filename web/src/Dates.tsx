import { CalendarDays } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

export interface Dates {
  kind: string
  months: number[]
  continuous: boolean
  season: string
  from: string
  until: string
  start: string
  end: string
  first: string
  last: string
}
export interface Series {
  label: string
  periods: { start: string; end: string }[]
  days: number
  skipped: number[]
  fixed: boolean
}
export interface Calendar {
  groups: Series[]
  part: number
  earliest: string
  latest: string
}

export const initial: Dates = {
  kind: 'months',
  months: [12],
  continuous: false,
  season: '12,1,2',
  from: '12-20',
  until: '01-05',
  start: '2024-02-29',
  end: '2024-02-29',
  first: '2017',
  last: '2025',
}
const months = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

export function title(d: Dates) {
  if (d.kind === 'fixed') return d.start === d.end ? d.start : d.start + ' – ' + d.end
  if (d.kind === 'recurring') return d.from + ' – ' + d.until
  if (d.kind === 'season')
    return ['Winter', 'Spring', 'Summer', 'Autumn'][['12,1,2', '3,4,5', '6,7,8', '9,10,11'].indexOf(d.season)]
  return d.months.length === 1 ? months[d.months[0] - 1] : d.continuous ? 'Continuous stay' : 'Compare months'
}

export function datesQuery(d: Dates) {
  const params = new URLSearchParams()
  if (d.kind === 'fixed') return new URLSearchParams({ fixed: 'true', start: d.start, end: d.end })
  if (['2017', '2021'].includes(d.first) && d.last === '2025')
    params.set('years', String(2026 - Number(d.first)))
  else {
    params.set('first', d.first)
    params.set('last', d.last)
  }
  if (d.kind === 'recurring') {
    params.set('start', d.from || 'invalid')
    params.set('end', d.until)
  } else {
    const choices = d.kind === 'season' ? d.season.split(',') : d.months
    if (!choices.length) params.set('month', '0')
    choices.forEach((m) => params.append('month', String(m)))
    if (d.kind === 'season' || d.continuous) params.set('continuous', 'true')
  }
  return params
}

export function DateEditor({ current, apply }: { current: Dates; apply: (dates: Dates) => void }) {
  const ref = useRef<HTMLDetailsElement>(null)
  const [form, setForm] = useState(current)
  const [preview, setPreview] = useState<{ key: string; calendar?: Calendar; error?: string }>()
  const key = datesQuery(form).toString()
  const update = (patch: Partial<Dates>) => setForm({ ...form, ...patch })
  const calendar = preview?.key === key ? preview.calendar : undefined
  useEffect(() => {
    const controller = new AbortController()
    async function read() {
      try {
        const response = await fetch('/api/preview?' + key, { signal: controller.signal })
        const data = await response.json()
        if (!response.ok)
          throw Error(typeof data.detail === 'string' ? data.detail : 'Check the years and dates.')
        if (!controller.signal.aborted) setPreview({ key, calendar: data })
      } catch (error) {
        if (!controller.signal.aborted) setPreview({ key, error: String(error) })
      }
    }
    void read()
    return () => controller.abort()
  }, [key])
  return (
    <details ref={ref} className="date-editor">
      <summary>
        <CalendarDays />
        <span>
          <span>Stay and dates</span>
          <small>
            {title(current)}
            {current.kind !== 'fixed' && ' · ' + current.first + '–' + current.last}
          </small>
        </span>
      </summary>
      <div className="inputs">
        <label>
          Stay type
          <select value={form.kind} onChange={(e) => update({ kind: e.target.value })}>
            <option value="months">Months</option>
            <option value="season">Season</option>
            <option value="recurring">Recurring dates</option>
            <option value="fixed">Historical dates</option>
          </select>
        </label>
        {form.kind !== 'fixed' && (
          <>
            <label>
              First year
              <input type="number" value={form.first} onChange={(e) => update({ first: e.target.value })} />
            </label>
            <label>
              Last year
              <input type="number" value={form.last} onChange={(e) => update({ last: e.target.value })} />
            </label>
          </>
        )}
        {form.kind === 'season' && (
          <label>
            Season
            <select value={form.season} onChange={(e) => update({ season: e.target.value })}>
              <option value="12,1,2">Winter · Dec–Feb</option>
              <option value="3,4,5">Spring · Mar–May</option>
              <option value="6,7,8">Summer · Jun–Aug</option>
              <option value="9,10,11">Autumn · Sep–Nov</option>
            </select>
          </label>
        )}
        {form.kind === 'recurring' && (
          <>
            <label>
              From MM-DD
              <input value={form.from} onChange={(e) => update({ from: e.target.value })} />
            </label>
            <label>
              To MM-DD
              <input value={form.until} onChange={(e) => update({ until: e.target.value })} />
            </label>
          </>
        )}
        {form.kind === 'fixed' && (
          <>
            <label>
              Start date
              <input type="date" value={form.start} onChange={(e) => update({ start: e.target.value })} />
            </label>
            <label>
              End date
              <input type="date" value={form.end} onChange={(e) => update({ end: e.target.value })} />
            </label>
          </>
        )}
      </div>
      {form.kind === 'months' && (
        <div className="inputs months">
          {months.map((m, i) => (
            <button
              key={m}
              aria-label={m}
              aria-pressed={form.months.includes(i + 1)}
              onClick={() => {
                update({
                  months: form.months.includes(i + 1)
                    ? form.months.filter((k) => k !== i + 1)
                    : [...form.months, i + 1],
                })
              }}
            >
              {m.slice(0, 3)}
            </button>
          ))}
          <label>
            <input
              type="checkbox"
              checked={form.continuous}
              onChange={(e) => update({ continuous: e.target.checked })}
            />
            One continuous stay
          </label>
        </div>
      )}
      {preview?.key === key && preview.error && <p role="alert">{preview.error}</p>}
      {calendar && (
        <>
          <p>
            Historical range {calendar.earliest} – {calendar.latest} UTC. Weather coverage varies.
          </p>
          {calendar.groups.map((g) => (
            <div key={g.label} className="preview">
              <strong>{g.label}</strong> ·{' '}
              <span>
                {g.periods.length} occurrence{g.periods.length === 1 ? '' : 's'} · {g.days} day
                {g.days === 1 ? '' : 's'}
              </span>
              {g.fixed && <p>One historical stay gives no multi-year evidence.</p>}
              {!g.periods.length && <p>No whole stay fits this window.</p>}
              {g.skipped.length > 0 && <p>Skipped years without a leap endpoint · {g.skipped.join(', ')}</p>}
              <div>
                {g.periods.map((p) => (
                  <small key={p.start}>
                    {p.end.slice(0, 4)} · {p.start} – {p.end}
                  </small>
                ))}
              </div>
            </div>
          ))}
        </>
      )}
      <button
        className="primary"
        disabled={!calendar}
        onClick={() => {
          if (ref.current) ref.current.open = false
          apply(form)
        }}
      >
        Apply dates
      </button>
    </details>
  )
}
