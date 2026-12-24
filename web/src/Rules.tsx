import { ListChecks } from 'lucide-react'
import { useRef, useState } from 'react'
import { MeasureFields, configured, symbol, type Registry, type Measure } from './Measures'
import { StatisticEditor, standard, statisticLabel, type Statistic } from './Statistics'

import type { Series } from './Dates'
import { signed } from './Reference'
export interface Rule {
  comparison: string
  frequency: number
  frequency_op: string
  metric: { measure: Measure; statistic: Statistic }
  operator: string
  target: number
  importance: string
}

interface Outcome {
  differences: (number | null)[]
  candidate: (number | null)[]
  baseline: (number | null)[]
  actual: number | null
  met: boolean | null
  weight: number
  earned: number | null
  sample: number
  hits: number | null
}
export interface Assessment {
  status: string
  score: number | null
  outcomes: Outcome[]
}
export const statuses: Record<string, string> = {
  eligible: 'Eligible',
  near_miss: 'Near misses',
  insufficient: 'Insufficient data',
}
const weights = {
  mandatory: 'Mandatory',
  low: 'Low · 1',
  medium: 'Medium · 2',
  high: 'High · 3',
  critical: 'Critical · 4',
}

export function RuleEditor({
  registry,
  rules,
  apply,
}: {
  registry: Registry
  rules: Rule[]
  apply: (r: Rule[]) => void
}) {
  const panel = useRef<HTMLDetailsElement>(null)
  const [draft, setDraft] = useState(rules)
  const add = () =>
    setDraft([
      ...draft,
      {
        metric: {
          measure: configured(registry, 'pleasant_winter_days'),
          statistic: { ...standard, method: 'frequency' },
        },
        operator: '>=',
        target: 50,
        importance: 'mandatory',
        comparison: 'absolute',
        frequency: 50,
        frequency_op: '>=',
      },
    ])
  return (
    <details className="date-editor" ref={panel}>
      <summary>
        <ListChecks />
        <span>
          <span>Rules and preferences</span>
          <small>
            {rules.length
              ? rules.length + (rules.length === 1 ? ' applied rule' : ' applied rules')
              : 'No rules applied'}
          </small>
        </span>
      </summary>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          apply(draft)
          if (panel.current) panel.current.open = false
        }}
      >
        <p>
          Every mandatory rule must pass. Preferences earn their full weight when met. Critical preferences
          can’t override a failed requirement.
        </p>
        {draft.map((rule, i) => {
          const { measure, statistic } = rule.metric
          const update = (patch: Partial<Rule>) =>
            setDraft(draft.map((r, j) => (i === j ? { ...r, ...patch } : r)))
          const unit = registry.definitions[measure.key].unit
          return (
            <fieldset key={i}>
              <legend>Rule {i + 1}</legend>
              <MeasureFields
                registry={registry}
                value={measure}
                onChange={(m) => update({ metric: { measure: m, statistic } })}
              />
              <label>
                Compare with
                <select
                  value={rule.comparison}
                  onChange={(e) => {
                    const comparison = e.target.value
                    update({
                      comparison,
                      ...(rule.comparison === 'absolute' && comparison !== 'absolute'
                        ? { target: 0, operator: '>' }
                        : {}),
                    })
                  }}
                >
                  <option value="absolute">Absolute target</option>
                  <option value="means">Reference · difference of means</option>
                  <option value="wins">Reference · frequency of wins</option>
                </select>
              </label>
              {rule.comparison === 'absolute' ? (
                <StatisticEditor
                  stat={statistic}
                  unit={unit}
                  operators={registry.operators}
                  change={(s) => update({ metric: { measure, statistic: s } })}
                />
              ) : (
                <p>Compare town minus reference in {unit}. Use &gt; 0 for more or &lt; 0 for less.</p>
              )}
              <div className="inputs">
                <label>
                  Rule target
                  <select
                    aria-label="Rule comparison"
                    value={rule.operator}
                    onChange={(e) => update({ operator: e.target.value })}
                  >
                    {registry.operators.map((op) => (
                      <option key={op} value={op}>
                        {symbol(op)}
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label="Rule target"
                    type="number"
                    step="any"
                    required
                    value={Number.isFinite(rule.target) ? rule.target : ''}
                    onChange={(e) => update({ target: e.target.valueAsNumber })}
                  />
                  {rule.comparison === 'absolute' && statistic.method === 'frequency' ? '%' : unit}
                </label>
                {rule.comparison === 'wins' && (
                  <label>
                    Win frequency
                    <select
                      aria-label="Frequency comparison"
                      value={rule.frequency_op}
                      onChange={(e) => update({ frequency_op: e.target.value })}
                    >
                      {registry.operators.map((op) => (
                        <option key={op} value={op}>
                          {symbol(op)}
                        </option>
                      ))}
                    </select>
                    <input
                      aria-label="Win frequency"
                      type="number"
                      step="any"
                      min={0}
                      max={100}
                      required
                      value={Number.isFinite(rule.frequency) ? rule.frequency : ''}
                      onChange={(e) => update({ frequency: e.target.valueAsNumber })}
                    />
                    %
                  </label>
                )}
                <label>
                  Importance
                  <select value={rule.importance} onChange={(e) => update({ importance: e.target.value })}>
                    {Object.entries(weights).map(([v, label]) => (
                      <option value={v} key={v}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="button" onClick={() => setDraft(draft.filter((_, k) => k !== i))}>
                  Remove rule
                </button>
              </div>
            </fieldset>
          )
        })}
        <div className="inputs">
          <button type="button" onClick={add}>
            Add rule
          </button>
          <button className="primary" type="submit">
            Apply rules
          </button>
        </div>
      </form>
    </details>
  )
}

export function Reasons({
  assessment,
  rules,
  registry,
  years,
  series,
}: {
  series?: Series
  assessment: Assessment
  rules: Rule[]
  registry: Registry
  years: number
}) {
  const { outcomes, score } = assessment
  return (
    <details className="annual">
      <summary>Why this result</summary>
      {outcomes.map((o, i) => {
        const r = rules[i]
        const { measure, statistic } = r.metric
        const { label, unit } = registry.definitions[measure.key]
        const suffix = statistic.method === 'frequency' ? '%' : ' ' + unit
        return (
          <div key={i}>
            <strong>
              {o.met === null ? 'Unknown' : o.met ? 'Passed' : 'Failed'} · {label}
            </strong>
            <small>
              {measure.conditions
                .map((c) => c.field + ' ' + symbol(c.operator) + ' ' + c.threshold + registry.fields[c.field])
                .join(', ')}
            </small>
            {r.comparison === 'absolute' ? (
              <small>
                {statisticLabel(statistic, unit)} ·{' '}
                {o.actual === null ? 'Unavailable' : o.actual.toFixed(2) + suffix} · target{' '}
                {symbol(r.operator)} {r.target}
                {suffix}
              </small>
            ) : (
              <>
                <small>
                  {r.comparison === 'wins' ? 'Wins' : 'Mean difference'} ·{' '}
                  {o.actual === null
                    ? 'Unavailable'
                    : signed(o.actual) + (r.comparison === 'wins' ? '%' : ' ' + unit)}{' '}
                  · target {symbol(r.operator)} {r.target} {unit}
                  {r.comparison === 'wins' && ' in ' + symbol(r.frequency_op) + ' ' + r.frequency + '%'}
                </small>
                <small>Town / reference · difference ({unit})</small>
                {o.differences.map((d, k) => (
                  <small key={k}>
                    {series?.periods[k].end.slice(0, 4)} · {o.candidate[k]?.toFixed(2) ?? '—'} /{' '}
                    {o.baseline[k]?.toFixed(2) ?? '—'} · {signed(d)}
                  </small>
                ))}
              </>
            )}
            <small>
              {o.hits !== null && o.hits + ' hits · '}
              {o.sample}/{years} stays · {r.importance}
              {!!o.weight && ' · ' + (o.earned ?? '?') + '/' + o.weight + ' points'}
            </small>
          </div>
        )
      })}
      {score !== null && (
        <p>
          {outcomes.reduce((s, o) => s + (o.earned ?? 0), 0)} / {outcomes.reduce((s, o) => s + o.weight, 0)}{' '}
          points · {score.toFixed(2)}%
        </p>
      )}
    </details>
  )
}

export interface Choice {
  months: Assessment[]
  status: string
  score: number | null
  passing: number[]
  winners: number[]
  ties: number[]
}

export function Months({
  choice,
  groups,
  rules,
  registry,
}: {
  choice: Choice
  groups: Series[]
  rules: Rule[]
  registry: Registry
}) {
  const labels = (indexes: number[]) => indexes.map((i) => groups[i].label).join(', ')
  return (
    <>
      {!!choice.winners.length && (
        <strong>
          {choice.score === null ? 'Best so far' : 'Best'} · {labels(choice.winners)}
        </strong>
      )}
      {!!choice.ties.length && <small>Possible tie · {labels(choice.ties)}</small>}
      {choice.score === null && !!choice.winners.length && (
        <small>A missing result could score higher.</small>
      )}
      {choice.months.map((m, i) => (
        <div key={i}>
          <small>
            {groups[i].label} · {!groups[i].periods.length ? 'Unavailable' : statuses[m.status]}
            {m.score !== null && ' · ' + m.score.toFixed(2) + '%'}
          </small>
          {!!rules.length && (
            <Reasons
              assessment={m}
              rules={rules}
              registry={registry}
              years={groups[i].periods.length}
              series={groups[i]}
            />
          )}
        </div>
      ))}
    </>
  )
}
