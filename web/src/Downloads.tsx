import { useEffect, useState, useEffectEvent } from 'react'
import { Download } from 'lucide-react'

export interface Estimate {
  automatic?: boolean
  token: string
  cells: number
  town: string
  reference: string
  cached: number
  missing: number
  requests: number
  bytes: number[] | null
  seconds: number[] | null
  periods: { start: string; end: string }[]
  dataset: string
  revision: string
  source: string
}
const format = (n: number) => n.toLocaleString('en-GB', { maximumFractionDigits: 2 })
const base = '/api/downloads'
async function request(path: string, method: string, body?: object, signal?: AbortSignal) {
  const response = await fetch(base + path, {
    method,
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const data = await response.json()
  if (!response.ok)
    throw Error(typeof data.detail === 'string' ? data.detail : 'Cannot check the local weather cache.')
  return data
}

export async function openTown(result: string, town: string): Promise<Estimate> {
  return request('/open', 'POST', { result, town })
}

export function CoveragePlan({ result, town, opened }: { result: string; town: string; opened?: Estimate }) {
  const [estimate, setEstimate] = useState<Estimate | undefined>(
    opened && !opened.automatic && opened.missing ? opened : undefined,
  )
  const [error, setError] = useState('')
  const [pending, setPending] = useState<'' | 'checking' | 'starting'>('')
  const [controller] = useState(() => new AbortController())
  useEffect(() => () => controller.abort(), [controller])
  async function check(id: string) {
    setError('')
    setPending('checking')
    setEstimate(undefined)
    try {
      const data: Estimate = await request('/preview', 'POST', { result, town: id }, controller.signal)
      if (!controller.signal.aborted) setEstimate(data)
    } catch (e) {
      if (!controller.signal.aborted) setError(String(e))
    } finally {
      setPending('')
    }
  }
  async function start() {
    if (!estimate) return
    setPending('starting')
    setError('')
    try {
      await request('/start/' + estimate.token, 'POST')
      setEstimate(undefined)
    } catch (e) {
      setError(String(e))
      setEstimate(undefined)
    } finally {
      setPending('')
    }
  }
  async function decline() {
    if (!estimate) return
    setEstimate(undefined)
    try {
      await request('/preview/' + estimate.token, 'DELETE')
    } catch {
      setError('Preview closed. No download started.')
    }
  }
  return (
    <section className="downloads" aria-label="Weather downloads">
      <small>
        Opening a town can fetch one missing cell for one month. Other gaps require confirmation. Restoring a
        search never starts a download.
      </small>
      {opened?.automatic && <p>Fetching one month of weather for the selected cell.</p>}
      <div className="inputs">
        <button disabled={!!pending} onClick={() => check('')}>
          <Download size={16} />
          Check search coverage
        </button>
        {town && (
          <button disabled={!!pending} onClick={() => check(town)}>
            Check selected town
          </button>
        )}
        <small role="status">
          {pending === 'checking' && 'Checking all six fields across the requested UTC days…'}
          {pending === 'starting' && 'Starting the approved download…'}
        </small>
      </div>
      {error && <p role="alert">{error}</p>}
      {estimate && (
        <div>
          <strong>
            {estimate.town ? 'Town ' + estimate.town : 'Entire applied area'} · {format(estimate.cells)}{' '}
            distinct cells{estimate.reference && ' including reference ' + estimate.reference}
          </strong>
          <p>
            {format(estimate.cached)} cached · {format(estimate.missing)} missing cell-days ·{' '}
            {format(estimate.requests)} requests
          </p>
          <details>
            <summary>Source and dates</summary>
            <p>
              {estimate.source} · {estimate.dataset} · {estimate.revision} · ECMWF IFS
            </p>
            {estimate.periods.map((p) => (
              <small key={p.start}>
                {p.start} – {p.end} UTC
              </small>
            ))}
          </details>
          {estimate.missing > 0 ? (
            <>
              <p>
                Estimated transfer{' '}
                {estimate.bytes ? estimate.bytes.map(format).join(' – ') + ' bytes' : 'unknown'} · time{' '}
                {estimate.seconds ? estimate.seconds.map(format).join(' – ') + ' seconds' : 'unknown'}
              </p>
              <small>
                Planning range for serial requests of up to 20 cells. Assumes 45–100 compressed bytes per
                cell-day, up to 1,000 extra bytes and 0.1–2.5 seconds per request. Longer intervals have
                unknown cost. Compression, server load and disk writes vary. Up to two retries per transient
                failure may triple traffic. No town-coordinate checks included.
              </small>
            </>
          ) : (
            <p>Complete for all six fields. No weather request needed.</p>
          )}
          <div className="inputs">
            {estimate.missing > 0 && (
              <button disabled={!!pending} className="primary" onClick={start}>
                Start download
              </button>
            )}
            <button disabled={!!pending} onClick={decline}>
              {estimate.missing ? 'Decline download' : 'Close coverage'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}

interface Progress {
  id: string
  state: string
  message: string
  total: number
  remaining: number
  written: number
  failed: number
  queued: number
  active: number
  attempts: number
  retries: number
  cells?: number
  dataset?: string
  revision?: string
  periods?: { start: string; end: string }[]
}

export function Transfer({ refresh }: { refresh: () => void }) {
  const [job, setJob] = useState<Progress>()
  const [error, setError] = useState('')
  const [busy, working] = useState(false)
  const [offline, setOffline] = useState(false)
  const update = useEffectEvent((next: Progress) => {
    setJob(next)
    if (
      job &&
      next.id &&
      (next.id !== job.id || next.written !== job.written || next.state !== job.state) &&
      !['queued', 'active'].includes(next.state)
    )
      refresh()
  })
  useEffect(() => {
    // Cancel older reads during a control request. Poll again even if its reply was lost.
    if (busy) return
    let timer: number
    const controller = new AbortController()
    async function read() {
      try {
        const data: Progress = await request('/status', 'GET', undefined, controller.signal)
        if (!controller.signal.aborted) {
          setOffline(false)
          update(data)
        }
      } catch {
        if (!controller.signal.aborted) setOffline(true)
      }
      if (!controller.signal.aborted) timer = window.setTimeout(read, 1500)
    }
    void read()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [busy])
  async function act(action: string) {
    setError('')
    working(true)
    try {
      const next = await request('/' + action, 'POST')
      setOffline(false)
      setJob(next)
      if (next.state === 'complete' || next.written > (job?.written ?? 0)) refresh()
    } catch (e) {
      setError(String(e))
    } finally {
      working(false)
    }
  }
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {offline && <p role="alert">Cannot read local download progress. Retrying…</p>}
      {job && job.state !== 'idle' && (
        <section aria-label="Weather transfer" className="downloads">
          <strong role="status">Weather download · {job.state}</strong>
          {job.total > 0 && (
            <p aria-live="polite">
              {format(job.written)} of {format(job.total)} cell-days written · {format(job.queued)} queued ·{' '}
              {format(job.active)} in progress · {format(job.failed)} failed · {format(job.remaining)}{' '}
              remaining
            </p>
          )}
          {job.periods && (
            <details>
              <summary>
                {job.cells} cells · {job.attempts} attempts including {job.retries} retries
              </summary>
              <small>
                {job.dataset} · {job.revision}
              </small>
              {job.periods.map((p) => (
                <small key={p.start}>
                  {p.start} – {p.end} UTC
                </small>
              ))}
            </details>
          )}
          {job.total > 0 && (
            <progress aria-label="Weather cell-days written" max={job.total} value={job.written} />
          )}
          {job.state === 'paused' && (
            <p>
              Resume checks published observations first. Only the remaining approved days will be requested.
            </p>
          )}
          {!['queued', 'active'].includes(job.state) && (
            <button disabled={busy} onClick={() => act('discard')}>
              {job.state === 'complete' ? 'Dismiss progress' : 'Forget download and keep cached days'}
            </button>
          )}
          {job.message && <p role="alert">{job.message}</p>}
          {['queued', 'active'].includes(job.state) && (
            <button disabled={busy} onClick={() => act('pause')}>
              Pause after this batch
            </button>
          )}
          {['paused', 'failed'].includes(job.state) && (
            <button disabled={busy} onClick={() => act('resume')}>
              {job.state === 'paused' ? 'Resume download' : 'Retry weather'}
            </button>
          )}
        </section>
      )}
    </>
  )
}
