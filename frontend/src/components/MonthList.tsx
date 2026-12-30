import { formatMonth } from '../lib/format'
import type { Summaries } from '../lib/types'
import { LawRow, type Row } from './LawRow'

const monthOf = ({ law }: Row) => formatMonth(law.published_at)

/** Laws under headings, in the order they come: the months, or others for a list that isn't sorted by date. */
export function MonthList({ rows, summaries, showOutcome, headingOf = monthOf }: {
  rows: Row[]
  summaries?: Summaries | null
  showOutcome?: boolean
  headingOf?: (row: Row) => string
}) {
  const groups = new Map<string, Row[]>()
  for (const row of rows) {
    const heading = headingOf(row)
    groups.set(heading, [...(groups.get(heading) ?? []), row])
  }
  return [...groups].map(([heading, list]) => (
    <section key={heading} aria-label={heading} className="mt-8 grid border-t-2 border-ink md:grid-cols-[11rem_minmax(0,1fr)]">
      <h2 className="pt-6 text-lg font-semibold">{heading}</h2>
      <ul className="divide-y divide-line">
        {list.map((r) => <LawRow key={r.law.id} {...r} summaries={summaries} showOutcome={showOutcome} />)}
      </ul>
    </section>
  ))
}
