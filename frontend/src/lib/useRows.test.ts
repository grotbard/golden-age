import { expect, it } from 'vitest'
import type { Law, Outcome as Step } from './types'
import { clearestBothWays, countRows } from './useRows'
import { computeVerdict, type Verdict } from './verdict'

let id = 0
const row = (kind: Verdict['kind'], score: number) => ({ law: { id: ++id }, verdict: { kind, score, contributions: [] } })

it('never lets one direction hide the other', () => {
  const rows = [row('positive', 1), row('positive', 1), row('positive', 1), row('positive', 1), row('negative', -0.5), row('mixed', 0)]
  expect(clearestBothWays(rows, new Map()).map((r) => r.verdict.kind)).toEqual(['positive', 'negative', 'positive', 'positive'])
})

it('shows at most one law from a chain, the clearest', () => {
  const rows = [row('positive', 0.5), row('negative', -1), row('positive', 0.4)]
  const [a, b, c] = rows.map((r) => r.law.id)
  expect(clearestBothWays(rows, new Map([[a, [0]], [b, [0, 1]]])).map((r) => r.law.id)).toEqual([c, b])
})

it('accounts for every analysed law exactly once, whatever the chains', () => {
  let seed = 7
  const pick = (n: number) => (seed = (seed * 48271) % 2147483647) % n
  const steps: (Step | 'extended')[] = ['extended', 'extended', 'extended', 'permanent', 'renewed', 'replaced']
  for (let run = 0; run < 300; run++) {
    const laws = Array.from({ length: 12 }, (_, i): Law => {
      const next = i < 11 && pick(3) > 0 ? i + 1 + pick(11 - i) : null
      return {
        id: i, title: 'חוק', term: 25, committee: null, published_at: null, analyzed_at: pick(4) ? '2026-01-01' : null,
        tags: pick(3) ? [{ axis: 'economy', direction: pick(2) ? 1 : -1 }] : [],
        repeal: pick(9) ? null : { effective_on: '2026-01-01', basis: 'ai', source_url: 'x', repealing: { id: 1, title: 'x', published_at: null } },
        repeals: [], domains: [],
        validity: {
          scope: pick(4) ? 'whole' : 'part', valid_until: pick(2) ? '2020-01-01' : null, at_latest: false, source: 'summary', law_url: null, summary_changed: false,
          basis: 'ai', extended_by: null, extended_until: null, followed_by: null, outcome: null, followed_until: null,
          followed_at_latest: false, next_id: next, next_step: next === null ? null : steps[pick(steps.length)],
        },
      }
    })
    const rows = laws.map((law) => ({ law, verdict: computeVerdict(law, { economy: { position: 2, importance: 1 } }) }))
    const c = countRows(rows)
    expect(c.analysed).toBe(laws.filter((l) => l.analyzed_at).length)
    expect(c.standing + c.pastDate + c.repealed + c.continued).toBe(c.analysed)
    expect(Object.values(c.counts).reduce((a, b) => a + b, 0)).toBe(c.standing)
  }
})
