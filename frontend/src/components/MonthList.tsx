import { formatMonth } from '../lib/format'
import type { Heading } from '../lib/score'
import type { Summaries } from '../lib/types'
import { Arrow } from './Arrow'
import { LawRow, type Row } from './LawRow'

const monthOf = ({ law }: Row): Heading => ({ key: formatMonth(law.published_at) })

/** Laws under headings, in the order they come: the months, or others for a list that isn't sorted by date. */
export function MonthList({ rows, summaries, showOutcome, headingOf = monthOf }: {
  rows: Row[]
  summaries?: Summaries | null
  showOutcome?: boolean
  headingOf?: (row: Row) => Heading
}) {
  const groups = new Map<string, { heading: Heading; list: Row[] }>()
  for (const row of rows) {
    const heading = headingOf(row)
    const group = groups.get(heading.key)
    if (group) group.list.push(row)
    else groups.set(heading.key, { heading, list: [row] })
  }
  return [...groups.values()].map(({ heading: { key, mark, text = key }, list }) => (
    <section key={key} aria-label={key} className="mt-8 grid border-t-2 border-ink md:grid-cols-[11rem_minmax(0,1fr)]">
      <h2 className="pt-6 text-lg font-semibold">{mark !== undefined && <><Arrow mark={mark} />{' '}</>}{text}</h2>
      <ul className="divide-y divide-line">
        {list.map((r) => <LawRow key={r.law.id} {...r} summaries={summaries} showOutcome={showOutcome} />)}
      </ul>
    </section>
  ))
}
