import { useEffect, useState } from 'react'
import { Bookmark, Star } from 'lucide-react'
import type { Dates } from './Dates'
import type { Rule } from './Rules'
import { readItems, writeItem, removeItem, type Item, type SavedSearch } from './personalStorage'
import type { Measure, Registry } from './Measures'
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

export function Personal({
  registry,
  snapshot,
  restored,
  open,
  select,
  selected,
}: {
  registry?: Registry
  snapshot?: Snapshot
  restored?: SavedSearch
  open: (item?: SavedSearch) => void
  select: (id: string) => void
  selected: string
}) {
  const [{ items, unsupported, error }, refresh] = useState(() => readItems(registry))
  const [message, setMessage] = useState('')
  const [search, setSearch] = useState(restored?.label ?? '')
  const [favourite, setFavourite] = useState('')
  const [editing, setEditing] = useState(restored)
  const saved = items.find((i) => i.kind === 'favourite' && i.id === selected)
  useEffect(() => {
    const read = () => refresh(readItems(registry))
    read()
    window.addEventListener('storage', read)
    return () => window.removeEventListener('storage', read)
  }, [registry])
  useEffect(() => {
    setFavourite(saved?.label ?? '')
  }, [selected, saved?.label])

  function change(item: Item, previous?: Item, remove = false) {
    try {
      if (remove) removeItem(item)
      else writeItem(item, previous)
      refresh(readItems(registry))
      if (item.kind === 'search' && (!remove || item.id === editing?.id))
        setEditing(remove ? undefined : item)
      setMessage((remove ? 'Removed ' : 'Saved ') + item.label + '.')
    } catch (e) {
      setMessage(
        e instanceof Error && !(e instanceof DOMException)
          ? e.message
          : 'Could not ' +
              (remove ? 'remove' : 'save') +
              ' this item. Check browser storage permissions and free space.',
      )
    }
  }

  function saveSearch(previous?: SavedSearch) {
    if (snapshot)
      change(
        { kind: 'search', id: previous?.id ?? crypto.randomUUID(), label: search.trim(), payload: snapshot },
        previous,
      )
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
        <p>Saved in this browser only. Clearing site data removes your saved items and defaults.</p>
        <div className="inputs">
          <label>
            <Bookmark size={15} />
            Search name
            <input type="text" maxLength={160} value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <button disabled={!snapshot || !search.trim()} onClick={() => saveSearch()}>
            Save new search
          </button>
          {editing && (
            <button disabled={!snapshot || !search.trim()} onClick={() => saveSearch(editing)}>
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
              disabled={!favourite.trim()}
              onClick={() =>
                change(
                  {
                    kind: 'favourite',
                    id: selected,
                    label: favourite.trim(),
                    payload: { source: snapshot?.source },
                  },
                  saved,
                )
              }
            >
              {saved ? 'Update favourite' : 'Save favourite'} · {selected}
            </button>
          </div>
        )}
        {!selected && <p>Inspect a town to save it as a favourite.</p>}
        <p aria-live="polite">{message}</p>
        {error && <p role="alert">{error}</p>}
        {unsupported.map((label, i) => (
          <p key={i}>{label} · Unsupported version preserved</p>
        ))}
        {items.map((item) => (
          <div key={item.kind + item.id} className="inputs">
            {item.kind === 'search' ? 'Search' : 'Favourite'}
            <button onClick={() => (item.kind === 'search' ? open(item) : select(item.id))}>
              {item.label}
            </button>
            <button onClick={() => change(item, undefined, true)}>Remove {item.label}</button>
          </div>
        ))}
      </details>
      {saved?.payload.source &&
        snapshot &&
        JSON.stringify(saved.payload.source) !== JSON.stringify(snapshot.source) && (
          <p>The data changed since this favourite was saved. Showing current evidence.</p>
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
