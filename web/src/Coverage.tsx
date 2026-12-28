import { Database } from 'lucide-react'

export function Coverage({ complete }: { complete?: boolean }) {
  const message =
    complete === undefined
      ? 'Checking weather coverage…'
      : complete
        ? '31 of 31 days cached'
        : 'December data missing or incomplete'
  return (
    <span className="coverage" role="status">
      <Database size={16} aria-hidden /> Sanremo · Dec 2025 · {message}
    </span>
  )
}
