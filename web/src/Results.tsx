import { useEffect, useState } from 'react'
import { ArrowDownWideNarrow, ChevronLeft, ChevronRight, Search } from 'lucide-react'

import { Area, MissingTown, type Geography } from './Area'

import { DateEditor, datesQuery, initial, title, type Series, type Calendar } from './Dates'

import {configured, MeasureEditor, useRegistry, type Measure} from './Measures'

import {Annual, standard, statisticLabel, type Statistic, type Summary} from './Statistics'

interface Town {
  summary:Summary
  missing_dates:number
  missing_inputs:number
  latitude:number
  longitude:number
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
interface Page extends Geography {
  calendar:Calendar
  total: number
  cells: number
  ranked: number
  rows: Town[]
}
const pageSize = 30
const number = (n: number) => n.toLocaleString('en-GB')

function TownTable({ rows, years,days,label,unit,stat,series }: {series?:Series,stat:Statistic,rows: Town[], years: number,days:number,label:string,unit:string}) {
  return <table>
    <thead><tr>
      <th>Cell rank</th><th>Town</th>
      <th>{statisticLabel(stat,unit)} · {label} ({stat.method==='frequency'?'%':unit})</th><th>Coverage</th>
    </tr></thead>
    <tbody>{rows.map(town => <tr key={town.id}>
      <td>{town.rank ?? '—'}</td>
      <td><strong>{town.name}</strong> <span className="country">{town.country}</span>
        <small>{town.latitude?.toFixed(3)}°, {town.longitude?.toFixed(3)}° · Cell {town.cell.split(':').slice(-2).join(' · ')}</small>
      </td>
      <td>
        <span className="measure">
          {stat.method!=='frequency' && unit==='days' && town.value!==null && <meter min={0} max={Math.max(1,days/Math.max(1,years))} value={town.value ?? 0} aria-hidden />}
          {stat.method==='frequency' && town.summary.hits!==null ? town.summary.hits+'/'+town.summary.size+' · '+town.value?.toFixed(2)+'%' : town.value?.toFixed(2) ?? 'Unavailable'}
        </span>
        {series && town.summary && <Annual summary={town.summary} series={series} unit={unit}/>}
        {town.rank === null && <small>{years?'Incomplete':'No complete stay'} · Unranked</small>}
      </td>
      <td>{town.occurrences}/{years} stays<small>{town.days}/{days} days</small>
        {!!town.missing_dates && <small>{town.missing_dates} missing dates</small>}
        {!!town.missing_inputs && <small>{town.missing_inputs} days missing inputs</small>}
        {!!town.zero_daylight && <small>{town.zero_daylight} days with zero daylight</small>}</td>
    </tr>)}</tbody>
  </table>
}

export function Results() {
  const [dates,setDates] = useState(initial)
  const [part,setPart] = useState(0)
  const years=2026-Number(dates.first)
  const [name, setName] = useState('')
  const [sort, setSort] = useState('rank')
  const [offset, setOffset] = useState(0)
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<{query:string, result?:Page, error?:string}>()
  const [area, setArea] = useState<{countries:string[],excluded:string[]}>()
  const {registry,failed,reload} = useRegistry()
  const [stat,setStat] = useState(standard)
  const [measure,setMeasure] = useState<Measure>()
  const current=measure ?? (registry && configured(registry,'pleasant_winter_days'))
  const definition=current && registry?.definitions[current.key]
  const params=datesQuery(dates)
  params.set('stat',JSON.stringify(stat))
  if(measure) params.set('measure',JSON.stringify(measure))
  for(const [k,v] of Object.entries({name,sort,offset,limit:pageSize,part})) params.set(k,String(v))
  area?.countries.forEach(code=>params.append('country',code))
  if (area) (area.excluded.length ? area.excluded : ['']).forEach(code=>params.append('exclude',code))
  const query = params.toString()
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
  const series=page?.calendar?.groups[part]
  return <>
    <div className="toolbar">
      <div>
        <h1>{title(dates)} in Europe</h1>
        <p>ECMWF IFS historical estimates · {dates.kind==='fixed'?'Single stay':dates.first+'–'+dates.last}</p>
      </div>
      {dates.kind!=='fixed' && <div className="switch" role="group" aria-label="Observation window">
        {[9,5].map(n => <button key={n} aria-pressed={years===n && dates.last==='2025'} onClick={() => {
          setOffset(0); setDates({...dates,first:String(2026-n),last:'2025'})
        }}>{2026-n}–2025</button>)}
      </div>}
    </div>
    <DateEditor key={JSON.stringify(dates)} current={dates} apply={value=>{setDates(value);setPart(0);setOffset(0)}}/>
    {page?.catalogue && <Area page={page} countries={area?.countries??[]} onApply={(countries,excluded)=>{
      setOffset(0); setArea({countries,excluded})
    }}/>}
    {failed && <button onClick={reload}>Reload weather measures</button>}
    {current && registry && <MeasureEditor registry={registry} current={current} stat={stat} apply={(m,s)=>{setOffset(0);setMeasure(m);setStat(s)}}/>}
    <section aria-label="Search results">
      <div className="toolbar">
        <label><Search size={17} aria-hidden />
          <input type="search" aria-label="Find a town" placeholder="Find a town" value={name}
            onChange={event => { setOffset(0); setName(event.target.value) }} />
        </label>
        {(page?.calendar?.groups.length??0)>1 && <label>Sort month<select value={part} onChange={e=>{setPart(Number(e.target.value));setOffset(0)}}>
          {page?.calendar.groups.map((g,i)=><option value={i} key={g.label}>{g.label}</option>)}
        </select></label>}
        <label><ArrowDownWideNarrow size={17} aria-hidden />
          <select aria-label="Sort results" value={sort} onChange={event => { setOffset(0); setSort(event.target.value) }}>
            <option value="rank">{stat.higher?'Highest first':'Lowest first'}</option>
            <option value="name">Town name</option>
          </select>
        </label>
      </div>
      {!active && <p aria-live="polite">Checking cached weather…</p>}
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
        {page.rows.length ? <TownTable stat={stat} series={series} label={definition?.label??'Pleasant winter days'} unit={definition?.unit??'days'} rows={page.rows} years={series?.periods.length??years} days={series?.days??years*31} /> : name.trim() ? <MissingTown key={name} name={name}/> : <p>No towns in the applied search area.</p>}
      </>}
    </section>
    <p className="credit">Towns from <a href="https://www.geonames.org/">GeoNames</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · Matched to ECMWF IFS cells</p>
  </>
}
