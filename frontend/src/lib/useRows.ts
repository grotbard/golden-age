import { useMemo } from 'react'
import type { Row } from '../components/LawRow'
import { countChains, type Counted, type ResultGroup } from './chains'
import { useAxes, useLaws } from './queries'
import { isOlder } from './covered'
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
  // Nobody checked which older laws were repealed or ended, so none is ever counted.
  const covered = useMemo(() => rows.filter((r) => !isOlder(r.law)), [rows])
  return { laws, rows, covered, topics, ...useMemo(() => countRows(covered), [covered]) }
}

/** Something to read in a list: a summary, or what the law repealed. */
export const hasText = (law: Law, summaries: Summaries) => Boolean(summaries[law.id]) || law.repeals.length > 0

/**
 * Void laws, repealed laws, laws past their stated date, and laws whose chain is counted by
 * another law are counted apart: the groups together account for every
 * analysed law, and outcomes cover the first.
 */
export function countRows(rows: Row[]) {
  const { groups, chains, lastNotAnalysed } = countChains(rows.map((r) => r.law))
  const size = (group: ResultGroup) => [...groups.values()].filter((g) => g === group).length
  const { analysed: standing, counts } = countOutcomes(rows.filter((r) => groups.get(r.law.id) === 'standing').map((r) => r.verdict))
  const [pastDate, repealed, voided, continued] = [size('past_date'), size('repealed'), size('void'), size('continued')]
  return { analysed: standing + pastDate + repealed + voided + continued, standing, pastDate, repealed, voided, continued, counts, groups, chains, lastNotAnalysed }
}

/**
 * The clearest laws, taking turns between the two directions so neither hides
 * the other. At most one from each chain.
 */
export function clearestBothWays<T extends { law: { id: number }; verdict: Verdict }>(rows: T[], chains: Counted['chains'], limit = 4): T[] {
  const seen = new Set<number>()
  const clear = rows
    .filter((r) => r.verdict.kind === 'positive' || r.verdict.kind === 'negative')
    .sort((a, b) => Math.abs(b.verdict.score) - Math.abs(a.verdict.score))
    .filter(({ law }) => {
      const own = chains.get(law.id) ?? []
      if (own.some((chain) => seen.has(chain))) return false
      own.forEach((chain) => seen.add(chain))
      return true
    })
  const side = (kind: 'positive' | 'negative') => clear.filter((r) => r.verdict.kind === kind)
  const [toward, away] = [side('positive'), side('negative')]
  const mixed: T[] = []
  for (let i = 0; i < limit; i++) mixed.push(...toward.slice(i, i + 1), ...away.slice(i, i + 1))
  return mixed.slice(0, limit)
}
