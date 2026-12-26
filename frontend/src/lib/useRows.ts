import { useMemo } from 'react'
import type { Row } from '../components/LawRow'
import { useAxes, useLaws } from './queries'
import type { Law, Summaries } from './types'
import { useSession } from './session'
import { computeVerdict, countOutcomes, type Verdict } from './verdict'

/** Every law with this visitor's verdict, worked out in the browser. */
export function useRows() {
  const laws = useLaws()
  const axes = useAxes()
  const { positions } = useSession()

  const rows = useMemo<Row[]>(
    () => (laws.data ?? []).map((law) => ({ law, verdict: computeVerdict(law, positions ?? {}) })),
    [laws.data, positions],
  )
  const topics = useMemo(
    () =>
      (axes.data ?? [])
        .map((axis) => ({ axis, count: rows.filter((r) => r.law.tags.some((t) => t.axis === axis.key)).length }))
        .filter((t) => t.count > 0),
    [axes.data, rows],
  )
  return { laws, rows, topics, ...useMemo(() => countRows(rows), [rows]) }
}

/** Something to read in a list: a summary, or what the law repealed. */
export const hasText = (law: Law, summaries: Summaries) => Boolean(summaries[law.id]) || law.repeals.length > 0

/**
 * Repealed laws are counted apart: the outcomes and `repealed` together
 * account for every analysed law.
 */
export function countRows(rows: Row[]) {
  const { analysed: standing, counts } = countOutcomes(rows.filter((r) => !r.law.repeal).map((r) => r.verdict))
  const repealed = rows.filter((r) => r.law.repeal && r.law.analyzed_at).length
  return { analysed: standing + repealed, standing, repealed, counts }
}

/** The clearest laws, taking turns between the two directions so neither hides the other. */
export function clearestBothWays<T extends { verdict: Verdict }>(rows: T[], limit = 4): T[] {
  const side = (kind: 'positive' | 'negative') =>
    rows.filter((r) => r.verdict.kind === kind).sort((a, b) => Math.abs(b.verdict.score) - Math.abs(a.verdict.score))
  const [toward, away] = [side('positive'), side('negative')]
  const mixed: T[] = []
  for (let i = 0; i < limit; i++) mixed.push(...toward.slice(i, i + 1), ...away.slice(i, i + 1))
  return mixed.slice(0, limit)
}
