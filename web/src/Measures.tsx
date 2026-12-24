import { StatisticEditor, type Statistic } from './Statistics'
import { useEffect, useRef, useState } from 'react'
import { Sun, CloudSun } from 'lucide-react'

export interface Condition {
  field: string
  operator: string
  threshold: number
}
export interface Measure {
  key: string
  version: number
  conditions: Condition[]
}
interface Definition {
  label: string
  unit: string
  aggregation: string
  version: number
  defaults: Condition[]
}
export interface Registry {
  fields: Record<string, string>
  operators: string[]
  definitions: Record<string, Definition>
}
const labels: Record<string, string> = {
  fraction: 'Sunlit daylight',
  sunshine: 'Sunshine',
  daylight: 'Daylight',
  low: 'Daily low',
  high: 'Daily high',
  rain: 'Rain',
  temperature: 'Daily mean',
}
const symbols: Record<string, string> = { '>=': '≥', '<=': '≤' }
export const symbol = (op: string) => symbols[op] ?? op

export function useRegistry() {
  const [registry, setRegistry] = useState<Registry>()
  const [failed, setFailed] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/measures', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw Error()
        return response.json()
      })
      .then(setRegistry)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    return () => controller.abort()
  }, [attempt])
  return {
    registry,
    failed,
    reload: () => {
      setFailed(false)
      retry(attempt + 1)
    },
  }
}

export function configured(registry: Registry, key: string): Measure {
  const { version, defaults } = registry.definitions[key]
  return { key, version, conditions: defaults }
}

export function MeasureFields({
  registry,
  value,
  onChange,
}: {
  registry: Registry
  value: Measure
  onChange: (m: Measure) => void
}) {
  const custom = value.key === 'combined_days'
  const edit = (index: number, patch: Partial<Condition>) =>
    onChange({ ...value, conditions: value.conditions.map((c, i) => (i === index ? { ...c, ...patch } : c)) })
  return (
    <>
      <label>
        Period measure
        <select value={value.key} onChange={(e) => onChange(configured(registry, e.target.value))}>
          {Object.entries(registry.definitions).map(([k, d]) => (
            <option key={k} value={k}>
              {d.label} ({d.unit})
            </option>
          ))}
        </select>
      </label>
      {value.conditions.map((c, i) => (
        <div className="inputs condition" key={i}>
          <label>
            <select
              aria-label={'Daily field ' + (i + 1)}
              disabled={!custom}
              value={c.field}
              onChange={(e) => edit(i, { field: e.target.value })}
            >
              {Object.keys(registry.fields).map((f) => (
                <option key={f} value={f}>
                  {labels[f]}
                </option>
              ))}
            </select>
          </label>
          <label>
            <select
              aria-label={'Comparison ' + (i + 1)}
              value={c.operator}
              onChange={(e) => edit(i, { operator: e.target.value })}
            >
              {registry.operators.map((op) => (
                <option key={op} value={op}>
                  {symbol(op)}
                </option>
              ))}
            </select>
          </label>
          <label>
            <input
              aria-label={'Threshold ' + (i + 1)}
              type="number"
              step="any"
              required
              value={Number.isFinite(c.threshold) ? c.threshold : ''}
              onChange={(e) => edit(i, { threshold: e.target.valueAsNumber })}
            />
            {registry.fields[c.field]}
          </label>
          {custom && value.conditions.length > 1 && (
            <button
              type="button"
              onClick={() => onChange({ ...value, conditions: value.conditions.filter((_, k) => i !== k) })}
            >
              Remove
            </button>
          )}
        </div>
      ))}
      {custom && (
        <button
          type="button"
          onClick={() =>
            onChange({
              ...value,
              conditions: [...value.conditions, { field: 'low', operator: '>=', threshold: 0 }],
            })
          }
        >
          Add condition
        </button>
      )}
    </>
  )
}

export function MeasureEditor({
  registry,
  current,
  stat,
  apply,
}: {
  registry: Registry
  current: Measure
  stat: Statistic
  apply: (m: Measure, s: Statistic) => void
}) {
  const details = useRef<HTMLDetailsElement>(null)
  const [options, setOptions] = useState(stat)
  const [draft, setDraft] = useState(current)
  return (
    <details ref={details} className="date-editor">
      <summary>
        <CloudSun />
        <span>
          <span>Weather measure</span>
          <small>{registry.definitions[current.key].label}</small>
        </span>
      </summary>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          apply(draft, options)
          if (details.current) details.current.open = false
        }}
      >
        <p>
          Daily conditions must all hold on the same UTC day. Each stay needs complete inputs for its measure.
        </p>
        <MeasureFields registry={registry} value={draft} onChange={setDraft} />
        <StatisticEditor
          stat={options}
          change={setOptions}
          unit={registry.definitions[draft.key].unit}
          operators={registry.operators}
        />
        <button className="primary" type="submit">
          Apply measure
        </button>
      </form>
    </details>
  )
}

export function MeasureDefinition({ current, registry }: { current: Measure; registry: Registry }) {
  return (
    <div className="definition">
      <Sun size={21} aria-hidden /> <strong>{registry.definitions[current.key].label}</strong>
      {current.conditions.map((c, i) => (
        <span key={i}>
          {labels[c.field]} {symbol(c.operator)} {c.threshold} {registry.fields[c.field]}
        </span>
      ))}
    </div>
  )
}
