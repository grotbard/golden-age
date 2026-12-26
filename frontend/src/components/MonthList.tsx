import { formatMonth } from '../lib/format'
import type { Summaries } from '../lib/types'
import { LawRow, type Row } from './LawRow'

export function MonthList({ rows, summaries, showOutcome }: { rows: Row[]; summaries?: Summaries | null; showOutcome?: boolean }) {
  const months = new Map<string, Row[]>()
  for (const row of rows) {
    const month = formatMonth(row.law.published_at)
    months.set(month, [...(months.get(month) ?? []), row])
  }
  return [...months].map(([month, list]) => (
    <section key={month} aria-label={month} className="mt-8 grid border-t-2 border-ink md:grid-cols-[11rem_minmax(0,1fr)]">
      <h2 className="pt-6 text-lg font-semibold">{month}</h2>
      <ul className="divide-y divide-line">
        {list.map((r) => <LawRow key={r.law.id} {...r} summaries={summaries} showOutcome={showOutcome} />)}
      </ul>
    </section>
  ))
}
