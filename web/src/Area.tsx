import { Globe2, Database } from 'lucide-react'
import { useEffect, useState } from 'react'

export interface Geography {
  countries: string[]
  excluded: string[]
  unmatched: Record<string, number>
  catalogue: {
    restricted: boolean
    date: string
    grid: string
    bounds: number[]
    cutoff: number
    cities: string
    countries: string
  }
}

const names = new Intl.DisplayNames(['en'], { type: 'region' })
const country = (code: string) => names.of(code) ?? code
const list = (codes: string[]) => new Intl.ListFormat('en').format(codes.map(country))

export function Area({
  page,
  countries,
  onApply,
}: {
  page: Geography
  countries: string[]
  onApply: (countries: string[], excluded: string[]) => void
}) {
  const { catalogue, excluded, unmatched } = page
  const [include, setInclude] = useState(countries)
  const [omit, setOmit] = useState(excluded)
  const codes = [...new Set([...page.countries, ...excluded])].sort((a, b) =>
    country(a).localeCompare(country(b)),
  )
  const [message, setMessage] = useState('')
  async function save() {
    setMessage('Saving…')
    try {
      const response = await fetch('/api/defaults', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ excluded: omit }),
      })
      if (!response.ok) throw Error()
      setMessage('Default exclusions saved.')
    } catch {
      setMessage('Could not save exclusions. Try again.')
    }
  }
  return (
    <>
      <details className="area">
        <summary>
          <Globe2 />
          <span>
            <span>Search area</span>
            <small>
              {countries.length ? list(countries) : 'Europe'}
              {excluded.length ? ' · Excluding ' + list(excluded) : ''}
            </small>
          </span>
        </summary>
        <div className="geography">
          <label>
            Countries to include
            <select
              multiple
              value={include}
              onChange={(e) => setInclude(Array.from(e.target.selectedOptions, (o) => o.value))}
            >
              {page.countries.map((c) => (
                <option key={c} value={c}>
                  {country(c)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Countries to exclude
            <select
              multiple
              value={omit}
              onChange={(e) => {
                const next = Array.from(e.target.selectedOptions, (o) => o.value)
                setOmit(catalogue.restricted ? [...new Set([...next, 'ES', 'FR'])] : next)
              }}
            >
              {codes.map((c) => (
                <option key={c} value={c}>
                  {country(c)}
                </option>
              ))}
            </select>
          </label>
          <div>
            <p>
              Leave the first list empty for Europe. Use ⌘-click to select multiple countries or clear a
              selection. Exclusions take priority.
            </p>
            {catalogue.restricted && (
              <p>
                Only the filtered catalogue is available. Start with --geonames to include France or Spain.
              </p>
            )}
            <div className="toolbar">
              <button type="button" onClick={() => setInclude([])}>
                All Europe
              </button>
              <button type="button" onClick={save}>
                Save exclusions as defaults
              </button>
              <button type="button" className="primary" onClick={() => onApply(include, omit)}>
                Apply area
              </button>
            </div>
            <p aria-live="polite">{message}</p>
          </div>
        </div>
      </details>
      <details className="area">
        <summary>
          <Database />
          <span>Catalogue &amp; coverage</span>
        </summary>
        <p>
          GeoNames · {catalogue.date} · CC BY 4.0 · {catalogue.grid} within {catalogue.cutoff} km
        </p>
        <p>Archive bounds (south, west, north, east) {catalogue.bounds.join(', ')}.</p>
        {Object.entries(unmatched).map(([key, count]) => (
          <p key={key}>
            {count.toLocaleString('en-GB')} towns · {key.replaceAll('_', ' ')}
          </p>
        ))}
        <small>
          Cities SHA-256 {catalogue.cities}
          <br />
          Countries SHA-256 {catalogue.countries}
        </small>
      </details>
    </>
  )
}

interface Place {
  id: string
  name: string
  country: string
  status: string
}

export function MissingTown({ name, select }: { name: string; select: (id: string) => void }) {
  const [matches, setMatches] = useState<Place[]>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/places?' + new URLSearchParams({ name }), { signal: controller.signal })
      .then((reply) => {
        if (!reply.ok) throw Error()
        return reply.json()
      })
      .then(setMatches)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    return () => controller.abort()
  }, [name])
  if (failed) return <p role="alert">Could not check the catalogue. Try again.</p>
  if (!matches) return <p>Looking up town…</p>
  if (!matches.length)
    return (
      <p>This name is not in the available catalogue. Check the spelling or use the full GeoNames files.</p>
    )
  return (
    <ul>
      {matches.map((t) => (
        <li key={t.id}>
          {t.name}, {country(t.country)} ·{' '}
          {t.status === 'matched' ? 'Outside the applied search area' : t.status.replaceAll('_', ' ')}
          {t.status === 'returned_cell_mismatch' && (
            <button onClick={() => select(t.id)}>Inspect assignment</button>
          )}
        </li>
      ))}
    </ul>
  )
}
