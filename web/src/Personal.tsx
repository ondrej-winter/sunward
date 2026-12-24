import { useEffect, useState } from 'react'
import { Bookmark, Star } from 'lucide-react'
import type { Dates } from './Dates'
import type { Rule } from './Rules'
import type { Measure } from './Measures'
import type { Statistic } from './Statistics'
import type { Geography } from './Area'

export interface MapView {
  shown: boolean
  center: [number, number]
  zoom: number
  mode: string
  colour: string
}
export const initialMap: MapView = { shown: false, center: [14, 49], zoom: 3, mode: 'auto', colour: 'metric' }

export interface Snapshot {
  version: 1
  scoring: 'binary-1-2-3-4-v1'
  area: { excluded: string[]; countries: string[]; bounds: number[] }
  dates: Dates
  part: number
  reference: string
  rules: Rule[]
  display: { measure: Measure; statistic: Statistic }
  category: string
  name: string
  sort: string
  selected: string
  view: MapView
  source: Geography['catalogue']
}
export interface Item {
  id: string
  kind: 'search' | 'favourite'
  label: string
  supported: boolean
  payload: Snapshot
}

export function Personal({
  snapshot,
  restored,
  open,
  select,
  selected,
}: {
  snapshot?: Snapshot
  restored?: Item
  open: (item?: Item) => void
  select: (id: string) => void
  selected: string
}) {
  const [items, setItems] = useState<Item[]>([])
  const [message, setMessage] = useState('')
  const [busy, working] = useState(false)
  const [search, setSearch] = useState(restored?.label ?? '')
  const [favourite, setFavourite] = useState('')
  const [editing, setEditing] = useState(restored?.id)
  const saved = items.find((i) => i.kind === 'favourite' && i.id === selected)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/personal', { signal: controller.signal })
      .then(async (r) => {
        const data = await r.json()
        if (!r.ok) throw Error(data.detail)
        if (!controller.signal.aborted) setItems(data)
      })
      .catch((e) => {
        if (!controller.signal.aborted) setMessage(String(e))
      })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    setFavourite(saved?.label ?? '')
  }, [selected, saved?.label])
  async function write(kind: Item['kind'], id: string, label: string, remove = false) {
    working(true)
    setMessage('')
    try {
      const response = await fetch('/api/personal/' + kind + '/' + encodeURIComponent(id), {
        method: remove ? 'DELETE' : 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: remove
          ? undefined
          : JSON.stringify({ label, payload: kind === 'search' ? snapshot : { source: snapshot?.source } }),
      })
      const data = await response.json()
      if (!response.ok)
        throw Error(typeof data.detail === 'string' ? data.detail : 'Check the name and settings.')
      setItems(data)
      if (kind === 'search' && (!remove || id === editing)) setEditing(remove ? undefined : id)
      setMessage(remove ? 'Removed ' + label + '.' : 'Saved ' + label + '.')
    } catch (e) {
      setMessage(String(e))
    } finally {
      working(false)
    }
  }
  const changed =
    restored && snapshot && JSON.stringify(restored.payload.source) !== JSON.stringify(snapshot.source)
  return (
    <>
      <details className="date-editor personal">
        <summary>
          <Bookmark />
          <span>Saved searches and favourites</span>
        </summary>
        <div className="inputs">
          <label>
            <Bookmark size={15} />
            Search name
            <input type="text" maxLength={160} value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <button
            disabled={busy || !snapshot || !search.trim()}
            onClick={() => write('search', crypto.randomUUID(), search)}
          >
            Save new search
          </button>
          {editing && (
            <button
              disabled={busy || !snapshot || !search.trim()}
              onClick={() => write('search', editing, search)}
            >
              Update search
            </button>
          )}
          <button onClick={() => open()}>New search</button>
        </div>
        {selected && (
          <div className="inputs">
            <label>
              <Star size={15} />
              Favourite name
              <input
                type="text"
                maxLength={160}
                value={favourite}
                onChange={(e) => setFavourite(e.target.value)}
              />
            </label>
            <button
              disabled={busy || !favourite.trim()}
              onClick={() => write('favourite', selected, favourite)}
            >
              {saved ? 'Update favourite' : 'Save favourite'} · {selected}
            </button>
          </div>
        )}
        {!selected && <p>Inspect a town to save it as a favourite.</p>}
        <p aria-live="polite">{message}</p>
        {items.map((item) => (
          <div key={item.kind + item.id} className="inputs">
            {item.kind === 'search' ? 'Search' : 'Favourite'}
            {item.supported ? (
              <button onClick={() => (item.kind === 'search' ? open(item) : select(item.id))}>
                {item.label}
              </button>
            ) : (
              <span>{item.label} · Unsupported version preserved</span>
            )}
            {item.supported && (
              <button disabled={busy} onClick={() => write(item.kind, item.id, item.label, true)}>
                Remove {item.label}
              </button>
            )}
          </div>
        ))}
      </details>
      {saved?.payload.source &&
        snapshot &&
        JSON.stringify(saved.payload.source) !== JSON.stringify(snapshot.source) && (
          <p>Local inputs changed since this favourite was saved. Showing current evidence.</p>
        )}
      {restored && (
        <p>
          Opened {restored.label}.{' '}
          {changed
            ? 'Catalogue, weather or verification data changed. Recomputed with current coverage.'
            : 'Results use current cached observations.'}
        </p>
      )}
    </>
  )
}
