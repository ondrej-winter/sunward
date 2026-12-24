import { MapPin } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Series } from './Dates'
import type { Summary } from './Statistics'

export interface Place {
  id: string
  name: string
  latitude: number
  longitude: number
  country: string
  status: string
}
export const signed = (n: number | null) => (n === null ? 'Unavailable' : (n > 0 ? '+' : '') + n.toFixed(2))

export function Reference({ current, select }: { current?: Place | null; select: (id: string) => void }) {
  const panel = useRef<HTMLDetailsElement>(null)
  const [name, setName] = useState('')
  const [matches, setMatches] = useState<Place[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setMatches([])
    if (!name.trim()) return
    fetch('/api/places?' + new URLSearchParams({ name }), { signal: controller.signal })
      .then((reply) => {
        if (!reply.ok) throw Error()
        return reply.json()
      })
      .then((places: Place[]) => {
        if (controller.signal.aborted) return
        const options = places.filter((p) => p.status === 'matched')
        setMatches(options)
        if (!options.length) setError('No supported town found.')
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Could not check the catalogue.')
      })
    return () => controller.abort()
  }, [name])
  return (
    <details className="area" ref={panel}>
      <summary>
        <MapPin />
        <span>
          <span>Change reference</span>
          <small>
            {current ? current.name + ', ' + current.country : current === null ? 'Unavailable' : 'Checking…'}
          </small>
        </span>
      </summary>
      <p>Search the entire catalogue. The reference can fall outside your filters.</p>
      <label>
        Reference town
        <input type="search" value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <p aria-live="polite">{error}</p>
      {matches.map((t) => (
        <button
          key={t.id}
          onClick={() => {
            select(t.id)
            setName('')
            if (panel.current) panel.current.open = false
          }}
        >
          {t.name}, {t.country} · {t.latitude.toFixed(3)}°, {t.longitude.toFixed(3)}° · {t.id}
        </button>
      ))}
    </details>
  )
}

export function Comparison({
  town,
  reference,
  baseline,
  series,
  summary,
  delta,
  unit,
  higher,
  frequency,
}: {
  frequency: boolean
  town: string
  reference: Place
  baseline: Summary
  series: Series
  summary: Summary & { value: number | null }
  delta: number | null
  unit: string
  higher: boolean
}) {
  const value = (n: number | null) => (n === null ? '—' : n.toFixed(2))
  return (
    <details className="annual">
      <summary>Compare with {reference.name}</summary>
      <strong>
        {town} {value(summary.value)} · {reference.name} {value(baseline.value)} {frequency ? '%' : unit}
      </strong>
      <small>
        Difference{' '}
        {delta === null ? 'unavailable' : signed(delta) + ' ' + (frequency ? 'percentage points' : unit)} ·{' '}
        {higher ? 'Higher' : 'Lower'} preferred
      </small>
      <small>Year · town / reference · difference ({unit})</small>
      {summary.annual.map((v, i) => {
        const b = baseline.annual[i]
        return (
          <small key={i}>
            {series.periods[i].end.slice(0, 4)} · {value(v)} / {value(b)} ·{' '}
            {signed(v === null || b === null ? null : v - b)}
          </small>
        )
      })}
    </details>
  )
}
