import { useEffect, useState } from 'react'
import { ArrowDownWideNarrow, ChevronLeft, ChevronRight, Search, Sun } from 'lucide-react'

interface Town {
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
interface Page {
  total: number
  cells: number
  ranked: number
  rows: Town[]
}
const pageSize = 30
const number = (n: number) => n.toLocaleString('en-GB')

function TownTable({ rows, years }: {rows: Town[], years: number}) {
  return <table>
    <thead><tr>
      <th>Cell rank</th><th>Town</th>
      <th>Mean pleasant days</th><th>Coverage</th>
    </tr></thead>
    <tbody>{rows.map(town => <tr key={town.id}>
      <td>{town.rank ?? '—'}</td>
      <td><strong>{town.name}</strong> <span className="country">{town.country}</span>
        <small>Cell {town.cell.split(':').slice(-2).join(' · ')}</small>
      </td>
      <td>
        <span className="measure">
          <meter min={0} max={31} value={town.value ?? 0} aria-hidden />
          {town.value?.toFixed(2) ?? 'Unavailable'}
        </span>
        {town.rank === null && <small>{town.zero_daylight ? 'Zero daylight' : 'Missing inputs'} · Unranked</small>}
      </td>
      <td>{town.occurrences}/{years} Dec<small>{town.days}/{years*31} days</small></td>
    </tr>)}</tbody>
  </table>
}

export function Results() {
  const [years, setYears] = useState(9)
  const [name, setName] = useState('')
  const [sort, setSort] = useState('rank')
  const [offset, setOffset] = useState(0)
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<{query:string, result?:Page, error?:string}>()
  const query = new URLSearchParams({years:String(years), name, sort, offset:String(offset), limit:String(pageSize)}).toString()
  useEffect(() => {
    const controller = new AbortController()
    async function read() {
      try {
        const response = await fetch('/api/results?' + query, {signal: controller.signal})
        const result = await response.json()
        if (!response.ok) throw Error(result.detail || 'Search unavailable')
        if (!controller.signal.aborted) setData({query, result})
      } catch (err) {
        if (!controller.signal.aborted) setData({query, error:err instanceof Error ? err.message : 'Search failed'})
      }
    }
    void read()
    return () => controller.abort()
  }, [query,attempt])
  const active = data?.query === query ? data : undefined
  const page = active?.result
  return <>
    <div className="toolbar">
      <div>
        <h1>December in Europe</h1>
        <p>Excluding France and Spain · ECMWF IFS historical estimates</p>
      </div>
      <div className="switch" role="group" aria-label="Observation window">
        {[9,5].map(n => <button key={n} aria-pressed={years===n} onClick={() => {
          setOffset(0); setYears(n)
        }}>{2026-n}–2025</button>)}
      </div>
    </div>
    <div className="definition">
      <Sun size={21} aria-hidden /> <strong>Pleasant winter day</strong>
      <span>≥ 50% of daylight sunny</span><span>High ≥ 15 °C</span><span>Rain &lt; 1 mm</span>
    </div>
    <section aria-label="Search results">
      <div className="toolbar">
        <label><Search size={17} aria-hidden />
          <input type="search" aria-label="Find a town" placeholder="Find a town" value={name}
            onChange={event => { setOffset(0); setName(event.target.value) }} />
        </label>
        <label><ArrowDownWideNarrow size={17} aria-hidden />
          <select aria-label="Sort results" value={sort} onChange={event => { setOffset(0); setSort(event.target.value) }}>
            <option value="rank">Most pleasant days</option>
            <option value="name">Town name</option>
          </select>
        </label>
      </div>
      {!active && <p aria-live="polite">Checking cached Decembers…</p>}
      {active?.error && <p role="alert">{active.error} <button onClick={() => {setData(undefined); retry(attempt+1)}}>Retry</button></p>}
      {page && <>
        <div className="toolbar">
          <p aria-live="polite"><strong>{number(page.total)} {page.total === 1 ? 'town' : 'towns'}</strong> · {number(page.ranked)} of {number(page.cells)} study cells ranked</p>
          <div className="paging">
            <span>{page.total ? number(offset+1) : 0}–{number(offset+page.rows.length)}</span>
            <button aria-label="Previous page" disabled={!offset} onClick={() => setOffset(offset-pageSize)}><ChevronLeft size={17}/></button>
            <button aria-label="Next page" disabled={offset+pageSize>=page.total} onClick={() => setOffset(offset+pageSize)}><ChevronRight size={17}/></button>
          </div>
        </div>
        {page.rows.length ? <TownTable rows={page.rows} years={years} /> : <p>No towns match this name.</p>}
      </>}
    </section>
  </>
}
