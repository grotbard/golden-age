import { expect, it } from 'vitest'
import { clearestBothWays } from './useRows'
import type { Verdict } from './verdict'

const row = (kind: Verdict['kind'], score: number) => ({ verdict: { kind, score, contributions: [] } })

it('never lets one direction hide the other', () => {
  const rows = [row('positive', 1), row('positive', 1), row('positive', 1), row('positive', 1), row('negative', -0.5), row('mixed', 0)]
  expect(clearestBothWays(rows).map((r) => r.verdict.kind)).toEqual(['positive', 'negative', 'positive', 'positive'])
})
