import {useRef,useState} from 'react'
import {MeasureFields, configured, symbol, type Registry, type Measure} from './Measures'
import {StatisticEditor,standard,statisticLabel,type Statistic} from './Statistics'

export interface Rule {
  metric:{measure:Measure,statistic:Statistic}
  operator:string
  target:number
  importance:string
}

interface Outcome {
  actual:number|null
  met:boolean|null
  weight:number
  earned:number|null
  sample:number
  hits:number|null
}
export interface Assessment {
  status:string
  score:number|null
  outcomes:Outcome[]
}
export const statuses:Record<string,string>={eligible:'Eligible',near_miss:'Near misses',insufficient:'Insufficient data'}
const weights={mandatory:'Mandatory',low:'Low · 1',medium:'Medium · 2',high:'High · 3',critical:'Critical · 4'}

export function RuleEditor({registry,rules,apply}:{registry:Registry,rules:Rule[],apply:(r:Rule[])=>void}) {
  const panel=useRef<HTMLDetailsElement>(null)
  const [draft,setDraft]=useState(rules)
  const add=()=>setDraft([...draft,{
    metric:{measure:configured(registry,'pleasant_winter_days'),statistic:{...standard,method:'frequency'}},
    operator:'>=',target:50,importance:'mandatory'
  }])
  return <details className="date-editor" ref={panel}>
    <summary>Rules and preferences</summary>
    <form onSubmit={e=>{e.preventDefault();apply(draft);if(panel.current)panel.current.open=false}}>
      <p>Every mandatory rule must pass. Preferences earn their full weight when met. Critical preferences can’t override a failed requirement.</p>
      {draft.map((rule,i)=>{
        const {measure,statistic}=rule.metric
        const update=(patch:Partial<Rule>)=>setDraft(draft.map((r,j)=>i===j?{...r,...patch}:r))
        const unit=registry.definitions[measure.key].unit
        return <fieldset key={i}>
          <legend>Rule {i+1}</legend>
          <MeasureFields registry={registry} value={measure} onChange={m=>update({metric:{measure:m,statistic}})}/>
          <StatisticEditor stat={statistic} unit={unit} operators={registry.operators} change={s=>update({metric:{measure,statistic:s}})}/>
          <div className="inputs">
            <label>Rule target<select aria-label="Rule comparison" value={rule.operator} onChange={e=>update({operator:e.target.value})}>
              {registry.operators.map(op=><option key={op} value={op}>{symbol(op)}</option>)}
            </select>
            <input aria-label="Rule target" type="number" step="any" required value={Number.isFinite(rule.target)?rule.target:''} onChange={e=>update({target:e.target.valueAsNumber})}/>
            {statistic.method==='frequency'?'%':unit}</label>
            <label>Importance<select value={rule.importance} onChange={e=>update({importance:e.target.value})}>
              {Object.entries(weights).map(([v,label])=><option value={v} key={v}>{label}</option>)}
            </select></label>
            <button type="button" onClick={()=>setDraft(draft.filter((_,k)=>k!==i))}>Remove rule</button>
          </div>
        </fieldset>
      })}
      <div className="inputs"><button type="button" onClick={add}>Add rule</button>
      <button className="primary" type="submit">Apply rules</button></div>
    </form>
  </details>
}

export function Reasons({assessment,rules,registry,years}:{assessment:Assessment,rules:Rule[],registry:Registry,years:number}){
  const {outcomes,score}=assessment
  return <details className="annual"><summary>Why this result</summary>
    {outcomes.map((o,i)=>{
      const r=rules[i]
      const {measure,statistic}=r.metric
      const {label,unit}=registry.definitions[measure.key]
      const suffix=statistic.method==='frequency'?'%':' '+unit
      return <div key={i}>
        <strong>{o.met===null?'Unknown':o.met?'Passed':'Failed'} · {label}</strong>
        <small>{measure.conditions.map(c=>c.field+' '+symbol(c.operator)+' '+c.threshold+registry.fields[c.field]).join(', ')}</small>
        <small>{statisticLabel(statistic,unit)} · {o.actual===null?'Unavailable':o.actual.toFixed(2)+suffix} · target {symbol(r.operator)} {r.target}{suffix}</small>
        <small>{o.hits!==null && o.hits+' hits · '}{o.sample}/{years} stays · {r.importance}{!!o.weight && ' · '+(o.earned??'?')+'/'+o.weight+' points'}</small>
      </div>
    })}
    {score!==null && <p>{outcomes.reduce((s,o)=>s+(o.earned??0),0)} / {outcomes.reduce((s,o)=>s+o.weight,0)} points · {score.toFixed(2)}%</p>}
  </details>
}
