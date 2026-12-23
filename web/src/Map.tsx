import { useEffect, useRef, useState } from 'react'
import { Map as MapIcon } from 'lucide-react'
import { Map as GLMap, NavigationControl, setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
setWorkerUrl(workerUrl)

interface Provider {
  tiles: string
  credit: string
  copyright: string
  report: string
  maxZoom: number
}

import { Layers, type Overlay } from './Layers'
export function GeographicMap(props: Overlay) {
  const [active, setActive] = useState<GLMap>()
  const { shown, center, zoom } = props.options
  const show = (shown: boolean) => props.configureView((old) => ({ ...old, shown }))
  const [attempt, retry] = useState(0)
  const [provider, configure] = useState<Provider>()
  const [state, setState] = useState('loading')
  const container = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!shown) return
    let map: GLMap | undefined
    const controller = new AbortController()
    setState('loading')
    async function start() {
      try {
        const response = await fetch('/map.json', { signal: controller.signal })
        const config: Provider = await response.json()
        if (
          !response.ok ||
          ![config.tiles, config.copyright, config.report].every((url) => url.startsWith('https://')) ||
          !config.credit
        )
          throw Error()
        if (!container.current || controller.signal.aborted) return
        configure(config)
        map = new GLMap({
          container: container.current,
          center,
          zoom,
          minZoom: 1,
          renderWorldCopies: false,
          attributionControl: false,
          cooperativeGestures: true,
          style: {
            version: 8,
            sources: {
              geography: { type: 'raster', tiles: [config.tiles], tileSize: 256, maxzoom: config.maxZoom },
            },
            layers: [
              { id: 'base', type: 'raster', source: 'geography', paint: { 'raster-saturation': -0.5 } },
            ],
          },
        })
        map.addControl(new NavigationControl({ showCompass: false }), 'top-left')
        const current = map
        map.on('load', () => {
          if (!controller.signal.aborted) setActive(current)
        })
        map.on('error', (e) => {
          console.warn('Map issue', e.error.message)
          if (!controller.signal.aborted) setState('error')
        })
        map.on('idle', () => {
          if (!controller.signal.aborted) setState((old) => (old === 'error' ? old : 'ready'))
        })
      } catch {
        if (!controller.signal.aborted) setState('error')
      }
    }
    void start()
    return () => {
      controller.abort()
      setActive(undefined)
      map?.remove()
    }
  }, [shown, attempt])
  return (
    <section className="map" aria-label="Geographic map">
      <div className="toolbar">
        <button onClick={() => show(!shown)} aria-expanded={shown}>
          <MapIcon size={16} />
          {shown ? 'Hide map' : 'Show map'}
        </button>
        {shown &&
          (state === 'error' ? (
            <div className="inputs" role="alert">
              Geographic map unavailable. Cached weather is still usable.
              <button onClick={() => retry(attempt + 1)}>Retry map</button>
            </div>
          ) : (
            <small>{state === 'ready' ? 'Map ready' : 'Loading map…'}</small>
          ))}
      </div>
      {shown && (
        <div className="basemap">
          <div className="canvas" ref={container} />
          {provider && (
            <div className="attribution">
              <a href={provider.copyright}>{provider.credit}</a> ·{' '}
              <a href={provider.report}>Report a map issue</a>
            </div>
          )}
        </div>
      )}
      {shown && active && <Layers map={active} {...props} />}
    </section>
  )
}
