import { symbol } from './Measures'
import type { Series } from './Dates'

export interface Statistic {
  method: string
  higher: boolean
  percentile: number
  operator: string
  target: number
}

export interface Summary {
  value: number | null
  annual: (number | null)[]
  deviation: number | null
  best_years: number[]
  worst_years: number[]
  hits: number | null
  size: number
}

export const standard: Statistic = { method: 'mean', higher: true, percentile: 90, operator: '>=', target: 2 }
const choices: Record<string, string> = {
  mean: 'Mean',
  median: 'Median',
  best: 'Best',
  worst: 'Worst',
  percentile: 'Percentile',
  frequency: 'Target frequency',
}
export function statisticLabel(s: Statistic, unit: string) {
  if (s.method === 'percentile') return 'P' + s.percentile
  if (s.method === 'frequency') return 'Share ' + symbol(s.operator) + ' ' + s.target + ' ' + unit
  return choices[s.method]
}

export function StatisticEditor({
  stat,
  change,
  unit,
  operators,
}: {
  stat: Statistic
  change: (s: Statistic) => void
  unit: string
  operators: string[]
}) {
  return (
    <div className="inputs">
      <label>
        Window statistic
        <select value={stat.method} onChange={(e) => change({ ...stat, method: e.target.value })}>
          {Object.entries(choices).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {stat.method === 'percentile' && (
        <label>
          Percentile
          <input
            type="number"
            min={0}
            max={100}
            step="any"
            required
            value={Number.isFinite(stat.percentile) ? stat.percentile : ''}
            onChange={(e) => change({ ...stat, percentile: e.target.valueAsNumber })}
          />
        </label>
      )}
      {stat.method === 'frequency' && (
        <label>
          Period target
          <select
            aria-label="Period comparison"
            value={stat.operator}
            onChange={(e) => change({ ...stat, operator: e.target.value })}
          >
            {operators.map((op) => (
              <option key={op} value={op}>
                {symbol(op)}
              </option>
            ))}
          </select>
          <input
            type="number"
            aria-label="Period target"
            required
            step="any"
            value={Number.isFinite(stat.target) ? stat.target : ''}
            onChange={(e) => change({ ...stat, target: e.target.valueAsNumber })}
          />
          {unit}
        </label>
      )}
      <label>
        Favour
        <select
          value={stat.higher ? 'higher' : 'lower'}
          onChange={(e) => change({ ...stat, higher: e.target.value === 'higher' })}
        >
          <option value="higher">Higher</option>
          <option value="lower">Lower</option>
        </select>
      </label>
    </div>
  )
}

export function Annual({ summary, series, unit }: { summary: Summary; series: Series; unit: string }) {
  const valid = summary.annual.filter((v): v is number => v !== null)
  return (
    <details className="annual">
      <summary>Annual values</summary>
      {summary.annual.map((v, i) => (
        <small key={i}>
          {series.periods[i].end.slice(0, 4)} · {v === null ? 'Unavailable' : v.toFixed(2) + ' ' + unit}
        </small>
      ))}
      {valid.length > 0 && (
        <>
          <small>Best · {summary.best_years.join(', ')}</small>
          <small>Worst · {summary.worst_years.join(', ')}</small>
          <small>
            Population deviation · {summary.deviation?.toFixed(2)} {unit}
          </small>
          <small>
            Sample · {summary.size} of {series.periods.length} stays
          </small>
        </>
      )}
      <small>Historical observations only. No forecast.</small>
    </details>
  )
}

export function LongestRun({ annual }: { annual: Summary['annual'] }) {
  const values = annual.filter((v): v is number => v !== null)
  const days = Math.max(...values)
  return (
    <small>
      Longest observed run · {values.length ? days + (days === 1 ? ' day' : ' days') : 'Unavailable'}
    </small>
  )
}
