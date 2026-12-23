import {useEffect,useState} from 'react'
import {Download} from 'lucide-react'

interface Estimate {
  token:string
  cells:number
  town:string
  reference:string
  cached:number
  missing:number
  requests:number
  bytes:number[]|null
  seconds:number[]|null
  periods:{start:string,end:string}[]
  dataset:string
  revision:string
  source:string
}
const format=(n:number)=>n.toLocaleString('en-GB',{maximumFractionDigits:2})
const base='/api/downloads'
async function request(path:string,method:string,body?:object,signal?:AbortSignal){
  const response=await fetch(base+path,{method,signal,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Cannot check the local weather cache.')
  return data
}

export function CoveragePlan({result,town}:{result:string,town:string}){
  const [estimate,setEstimate]=useState<Estimate>()
  const [error,setError]=useState('')
  const [pending,setPending]=useState(false)
  const [controller]=useState(()=>new AbortController())
  useEffect(()=>()=>controller.abort(),[controller])
  async function check(id:string){
    setError('');setPending(true);setEstimate(undefined)
    try{
      const data:Estimate=await request('/preview','POST',{result,town:id},controller.signal)
      if(!controller.signal.aborted)setEstimate(data)
    }catch(e){if(!controller.signal.aborted)setError(String(e))}
    finally{setPending(false)}
  }
  async function decline(){
    if(!estimate)return
    setEstimate(undefined)
    try{await request('/preview/'+estimate.token,'DELETE')}
    catch{setError('Preview closed. No download started.')}
  }
  return <section className="downloads" aria-label="Weather downloads">
    <div className="inputs">
      <button disabled={pending} onClick={()=>check('')}><Download size={16}/>Check search coverage</button>
      {town && <button disabled={pending} onClick={()=>check(town)}>Check selected town</button>}
      {pending && <small aria-live="polite">Checking all six fields across the requested UTC days…</small>}
    </div>
    {error && <p role="alert">{error}</p>}
    {estimate && <div>
      <strong>{estimate.town?'Town '+estimate.town:'Entire applied area'} · {format(estimate.cells)} distinct cells{estimate.reference && ' including reference '+estimate.reference}</strong>
      <p>{format(estimate.cached)} cached · {format(estimate.missing)} missing cell-days · {format(estimate.requests)} requests</p>
      <details><summary>Source and dates</summary>
        <p>{estimate.source} · {estimate.dataset} · {estimate.revision} · ECMWF IFS</p>
        {estimate.periods.map(p=><small key={p.start}>{p.start} – {p.end} UTC</small>)}
      </details>
      {estimate.missing>0?<><p>Estimated transfer {estimate.bytes?estimate.bytes.map(format).join(' – ')+' bytes':'unknown'} · time {estimate.seconds?estimate.seconds.map(format).join(' – ')+' seconds':'unknown'}</p>
        <small>Planning range for serial requests of up to 20 cells. Assumes 45–100 compressed bytes per cell-day, up to 1,000 extra bytes and 0.1–2.5 seconds per request. Longer intervals have unknown cost. Compression, server load and disk writes vary. Up to two retries per transient failure may triple traffic. No town-coordinate checks included.</small>
      </>:<p>Complete for all six fields. No weather request needed.</p>}
      <div className="inputs"><button onClick={decline}>{estimate.missing?'Decline download':'Close coverage'}</button></div>
    </div>}
  </section>
}
