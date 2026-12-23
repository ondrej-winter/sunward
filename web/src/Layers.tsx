import { useEffect, useRef, useState } from 'react'
import type { GeoJSONSource, Map as GLMap, MapMouseEvent } from 'maplibre-gl'
import type { Page } from './Results'
import { statuses } from './Rules'
import { signed, type Place } from './Reference'

interface Point {
  lat: number
  lon: number
  value: number | null
  name?: string
  id?: string
  country?: string
  cell?: string
  count?: number
  missing?: number
  winners?: number[]
  ties?: number[]
  score?: number | null
}
interface Features {
  points: Point[]
  selected: Place | null
  towns: number
  cells: number
  missing: number
  min: number | null
  max: number | null
  total: number
  limit: number
}
import type { MapView } from './Personal'
import type { Dispatch, SetStateAction } from 'react'
export interface Overlay {
  options: MapView
  configureView: Dispatch<SetStateAction<MapView>>
  page?: Page
  selected: string
  select: (id: string) => void
  category: string
  name: string
  label: string
  higher: boolean
  unit: string
  preferences: boolean
  apply: (bounds: number[]) => void
  refresh: () => void
}
const labels: Record<string, string> = {
  region: 'Regional heatmap',
  cell: 'Native cells',
  town: 'Town markers',
}
function position(map: GLMap) {
  const b = map.getBounds()
  return {
    bounds: [b.getSouth(), Math.max(-180, b.getWest()), b.getNorth(), Math.min(180, b.getEast())],
    zoom: map.getZoom(),
  }
}

export function Layers({
  map,
  options,
  configureView,
  page,
  selected,
  select,
  category,
  name,
  label,
  higher,
  unit,
  preferences,
  apply,
  refresh,
}: Overlay & { map: GLMap }) {
  const [view, setView] = useState(() => position(map))
  const { mode, colour } = options
  const setMode = (mode: string) => configureView((old) => ({ ...old, mode }))
  const setColour = (colour: string) => configureView((old) => ({ ...old, colour }))
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState<Features>()
  const [error, setError] = useState(false)
  const [picked, pick] = useState<Point[]>([])
  const last = useRef(selected)
  const layer = mode === 'auto' ? (view.zoom < 6 ? 'region' : view.zoom < 9 ? 'cell' : 'town') : mode
  const group = page?.calendar.groups[page.calendar.part]
  const output = colour === 'score' && !preferences ? 'metric' : colour
  const caption =
    output === 'score'
      ? 'Preference score'
      : group?.label +
        ' · ' +
        label +
        (output === 'delta' ? ' − ' + (page?.reference?.name ?? 'missing reference') : '')
  const suffix = output === 'score' ? '%' : output === 'delta' && unit === '%' ? 'percentage points' : unit
  const bestHigh = output === 'score' || higher
  const query = new URLSearchParams({
    layer,
    category,
    selected,
    colour: output,
    name,
    offset: String(offset),
  })
  view.bounds.forEach((n) => query.append('bounds', String(n)))
  const url = page ? '/api/map/' + page.result + '?' + query.toString() : ''
  const value = (n: number | null) =>
    n === null ? 'Unavailable' : (output === 'delta' ? signed(n) : n.toFixed(2)) + ' ' + suffix

  useEffect(() => {
    const update = () => {
      setView(position(map))
      setOffset(0)
      configureView((old) => ({ ...old, center: map.getCenter().toArray(), zoom: map.getZoom() }))
    }
    const listener = map.on('moveend', update)
    map.addSource('observations', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
    map.addLayer({
      id: 'samples',
      source: 'observations',
      type: 'circle',
      paint: {
        'circle-color': ['get', 'colour'],
        'circle-stroke-color': ['case', ['get', 'active'], '#142e40', '#ffffff'],
        'circle-radius': ['get', 'radius'],
        'circle-opacity': 0.88,
        'circle-stroke-width': ['case', ['get', 'active'], 4, 1],
      },
    })
    return () => {
      listener.unsubscribe()
      if (map.getStyle() && map.getLayer('samples')) map.removeLayer('samples')
      if (map.getStyle() && map.getSource('observations')) map.removeSource('observations')
    }
  }, [map])

  useEffect(() => {
    setOffset(0)
  }, [page?.result, category, name, mode])
  useEffect(() => {
    const controller = new AbortController()
    const source = map.getSource<GeoJSONSource>('observations')
    setError(false)
    setData(undefined)
    pick([])
    source?.setData({ type: 'FeatureCollection', features: [] })
    if (!url) return
    fetch(url, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error()
        return r.json()
      })
      .then((d: Features) => {
        if (controller.signal.aborted) return
        if (d.selected && selected !== last.current) {
          last.current = selected
          map.jumpTo({
            center: [d.selected.longitude, d.selected.latitude],
            zoom: Math.max(map.getZoom(), 10),
          })
        }
        if (!selected) last.current = ''
        setData(d)
        const min = d.min ?? 0,
          max = d.max ?? 0
        const palette = ['#bc5424', '#dc8841', '#d6bd55', '#5ea982', '#006657']
        source?.setData({
          type: 'FeatureCollection',
          features: d.points.map((p, index) => {
            const level = max === min ? 2 : Math.round((4 * ((p.value ?? min) - min)) / (max - min))
            const active =
              !!selected &&
              (layer === 'cell'
                ? p.cell === (d.selected as (Place & { cell: string }) | null)?.cell
                : p.id === selected)
            return {
              type: 'Feature',
              geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
              properties: {
                index,
                active,
                radius: active ? 10 : layer === 'region' ? 7 : 6,
                colour: p.value === null ? '#66748a' : palette[bestHigh ? level : 4 - level],
              },
            }
          }),
        })
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true)
      })
    return () => controller.abort()
  }, [url, map, selected, layer, bestHigh])

  useEffect(() => {
    if (!data) return
    const click = (event: MapMouseEvent) => {
      const points = map
        .queryRenderedFeatures(event.point, { layers: ['samples'] })
        .map((f) => data.points[f.properties.index])
        .filter(Boolean)
      pick(points)
      if (points.length === 1 && points[0].id) select(points[0].id)
    }
    const listener = map.on('click', click)
    return () => listener.unsubscribe()
  }, [map, data, select])
  const describe = (p: Point) => (
    <>
      {p.name
        ? p.name + ', ' + p.country + ' · ' + p.cell
        : p.count + ' contributing cells · ' + p.missing + ' unavailable'}{' '}
      · {value(p.value)}
      {!!p.winners?.length && (
        <strong>
          {' '}
          · {p.score === null ? 'Best so far' : 'Best'} ·{' '}
          {p.winners.map((i) => page?.calendar.groups[i].label).join(', ')}
        </strong>
      )}
      {!!p.ties?.length &&
        ' · Possible tie · ' + p.ties.map((i) => page?.calendar.groups[i].label).join(', ')}
    </>
  )
  return (
    <div className="layers">
      <div className="inputs">
        <label>
          Layer
          <select aria-label="Layer" value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="auto">Automatic</option>
            {Object.entries(labels).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          Colour by
          <select aria-label="Colour by" value={output} onChange={(e) => setColour(e.target.value)}>
            <option value="metric">Weather measure</option>
            <option value="delta">Reference difference</option>
            {preferences && <option value="score">Preference score</option>}
          </select>
        </label>
        <button disabled={!page} onClick={() => apply(view.bounds)}>
          Apply visible area
        </button>
      </div>
      <strong>
        {labels[layer]} · {statuses[category]}
      </strong>{' '}
      <small>Zoom {view.zoom.toFixed(1)}</small>
      {error ? (
        <p role="alert">
          Map results expired or unavailable. <button onClick={refresh}>Refresh results</button>
        </p>
      ) : !data ? (
        <p>Checking visible observations…</p>
      ) : (
        <>
          <div className="inputs">
            <span>
              {caption} · {bestHigh ? 'Higher' : 'Lower'} preferred
            </span>
            {data.min !== null && (
              <>
                <span>{value(bestHigh ? data.min : data.max)}</span>
                <span className="scale" />
                <span>{value(bestHigh ? data.max : data.min)}</span>
              </>
            )}
            <span>
              <span style={{ color: '#66748a' }}>●</span> Grey · unavailable
            </span>
          </div>
          <small>
            {data.towns} towns · {data.cells - data.missing} contributing cells · {data.missing} unavailable.
            Blank areas have no represented samples.
          </small>
          {layer === 'region' && (
            <small>
              Each dot averages available values once per native cell in its region. No interpolation.
            </small>
          )}
          {data.total > data.limit && (
            <div className="inputs">
              <button disabled={offset === 0} onClick={() => setOffset(offset - data.limit)}>
                Previous markers
              </button>
              {offset + 1}–{offset + data.points.length} of {data.total}
              <button
                disabled={offset + data.limit >= data.total}
                onClick={() => setOffset(offset + data.limit)}
              >
                Next markers
              </button>
            </div>
          )}
          {picked.map((p, i) => (
            <div key={i}>
              {describe(p)}{' '}
              {p.id ? (
                <button onClick={() => select(p.id!)}>Inspect {p.name}</button>
              ) : (
                <button onClick={() => map.jumpTo({ center: [p.lon, p.lat], zoom: view.zoom + 2 })}>
                  Zoom here
                </button>
              )}
            </div>
          ))}
          {data.selected && (
            <small>
              Selected · {data.selected.name}, {data.selected.country}
            </small>
          )}
          <details>
            <summary>Visible samples as text</summary>
            <ol>
              {data.points.map((p, i) => (
                <li key={i}>
                  <button
                    onClick={() =>
                      p.id ? select(p.id) : map.jumpTo({ center: [p.lon, p.lat], zoom: view.zoom + 2 })
                    }
                  >
                    {p.lat.toFixed(3)}°, {p.lon.toFixed(3)}° · {describe(p)}
                  </button>
                </li>
              ))}
            </ol>
          </details>
        </>
      )}
    </div>
  )
}
