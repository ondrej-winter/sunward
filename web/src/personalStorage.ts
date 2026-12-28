import type { Registry } from './Measures'
import type { Snapshot } from './Personal'

const prefix = 'sunward.v1.'
const exclusionsKey = prefix + 'excluded'
const itemsPrefix = prefix + 'item.'

type Identity = { id: string; label: string }
export type SavedSearch = Identity & { kind: 'search'; payload: Snapshot }
type Favourite = Identity & { kind: 'favourite'; payload: { source?: Snapshot['source'] } }
export type Item = SavedSearch | Favourite

function codes(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((c) => typeof c === 'string' && /^[A-Z]{2}$/.test(c))
}

export function defaultExclusions(): string[] | undefined {
  try {
    const raw = localStorage.getItem(exclusionsKey)
    const value = raw && JSON.parse(raw)
    if (codes(value)) return value
  } catch {
    // Search still works with the catalogue's defaults when storage is unavailable.
  }
}

export function saveExclusions(countries: string[]) {
  localStorage.setItem(exclusionsKey, JSON.stringify(countries))
}

// Check the fields used by the editors before restoring an untrusted snapshot.
// The results API still validates the query against the active catalogue.
function supported(s: Snapshot, registry: Registry) {
  function metric({ measure, statistic }: Snapshot['display']) {
    return (
      typeof measure.key === 'string' &&
      Object.hasOwn(registry.definitions, measure.key) &&
      registry.definitions[measure.key].version === measure.version &&
      Array.isArray(measure.conditions) &&
      measure.conditions.every(
        (c) => typeof c.field === 'string' && typeof c.operator === 'string' && Number.isFinite(c.threshold),
      ) &&
      ['mean', 'median', 'best', 'worst', 'percentile', 'frequency'].includes(statistic.method) &&
      typeof statistic.higher === 'boolean' &&
      typeof statistic.operator === 'string' &&
      Number.isFinite(statistic.percentile) &&
      Number.isFinite(statistic.target)
    )
  }
  const { area, dates, view } = s
  return (
    s.version === 1 &&
    s.scoring === 'binary-1-2-3-4-v1' &&
    ['months', 'season', 'fixed', 'recurring'].includes(dates.kind) &&
    ['eligible', 'near_miss', 'insufficient'].includes(s.category) &&
    ['name', 'preference', 'rank'].includes(s.sort) &&
    ['auto', 'region', 'cell', 'town'].includes(view.mode) &&
    ['metric', 'score', 'delta'].includes(view.colour) &&
    codes(area.excluded) &&
    codes(area.countries) &&
    Array.isArray(area.bounds) &&
    [0, 4].includes(area.bounds.length) &&
    area.bounds.every(Number.isFinite) &&
    Array.isArray(dates.months) &&
    dates.months.every((m) => Number.isInteger(m) && m >= 1 && m <= 12) &&
    typeof dates.continuous === 'boolean' &&
    [
      dates.season,
      dates.from,
      dates.until,
      dates.start,
      dates.end,
      dates.first,
      dates.last,
      s.reference,
      s.name,
      s.selected,
    ].every((v) => typeof v === 'string') &&
    s.source !== null &&
    typeof s.source === 'object' &&
    Number.isInteger(s.part) &&
    s.part >= 0 &&
    typeof view.shown === 'boolean' &&
    Array.isArray(view.center) &&
    view.center.length === 2 &&
    view.center.every(Number.isFinite) &&
    Number.isFinite(view.zoom) &&
    metric(s.display) &&
    Array.isArray(s.rules) &&
    s.rules.every(
      (r) =>
        metric(r.metric) &&
        Number.isFinite(r.target) &&
        Number.isFinite(r.frequency) &&
        [r.operator, r.importance, r.frequency_op, r.comparison].every((v) => typeof v === 'string'),
    )
  )
}

function keyOf(item: Item) {
  return itemsPrefix + item.kind + '.' + item.id
}

export function readItems(registry?: Registry) {
  const items: Item[] = []
  const unsupported: string[] = []
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i)
      if (!key?.startsWith(itemsPrefix)) continue
      const raw = localStorage.getItem(key)
      if (raw === null) continue
      let label = 'Unreadable item'
      try {
        const item: Item = JSON.parse(raw)
        if (typeof item.label === 'string' && item.label.trim()) label = item.label
        if (item.kind === 'search' && !registry) continue
        if (
          typeof item.id === 'string' &&
          item.id &&
          item.label === label &&
          key === keyOf(item) &&
          (item.kind === 'favourite'
            ? typeof item.payload === 'object' &&
              item.payload !== null &&
              Object.keys(item.payload).every((k) => k === 'source')
            : item.kind === 'search' && registry && supported(item.payload, registry))
        ) {
          items.push(item)
        } else unsupported.push(label)
      } catch {
        unsupported.push(label)
      }
    }
    items.sort((a, b) => a.label.localeCompare(b.label))
    return { items, unsupported }
  } catch {
    return { items, unsupported, error: 'Cannot read saved items. Allow site storage in this browser.' }
  }
}

// Separate keys keep one tab's edit from replacing unrelated items in another.
export function writeItem(item: Item, previous?: Item) {
  const key = keyOf(item)
  const stored = localStorage.getItem(key)
  if (stored !== (previous ? JSON.stringify(previous) : null)) {
    throw new Error('Saved item changed or is unreadable. Reopen it before editing.')
  }
  localStorage.setItem(key, JSON.stringify(item))
}

export function removeItem(item: Item) {
  const key = keyOf(item)
  if (localStorage.getItem(key) !== JSON.stringify(item))
    throw new Error('Saved item changed. Reload before removing it.')
  localStorage.removeItem(key)
}
