import { expect, it } from 'vitest'
import { computeVerdict, countOutcomes } from './verdict'

const law = (...tags: [string, number][]) => ({
  analyzed_at: '2026-01-01',
  tags: tags.map(([axis, direction]) => ({ axis, direction })),
})
const view = (position: number, importance = 1) => ({ position, importance })

it('is symmetric: opposite views get opposite verdicts', () => {
  const l = law(['economy', 2])
  expect(computeVerdict(l, { economy: view(2) })).toMatchObject({ kind: 'positive', score: 1 })
  expect(computeVerdict(l, { economy: view(-2) })).toMatchObject({ kind: 'negative', score: -1 })
})

it('weighs topics by importance', () => {
  const l = law(['economy', 1], ['welfare', 1])
  expect(computeVerdict(l, { economy: view(2), welfare: view(-2) }).kind).toBe('mixed')
  expect(computeVerdict(l, { economy: view(2, 2), welfare: view(-2, 1) }).score).toBeCloseTo(1 / 3)
})

it('ignores topics the user skipped', () => {
  const l = law(['economy', 1], ['welfare', 1])
  expect(computeVerdict(l, { economy: view(2), welfare: view(-2, 0) }).score).toBe(1)
})

it('says so when there is nothing to compare', () => {
  expect(computeVerdict({ analyzed_at: null, tags: [] }, {}).kind).toBe('not_analyzed')
  expect(computeVerdict(law(), {}).kind).toBe('no_impact')
  expect(computeVerdict({ ...law(), tag_left_out: true }, {}).kind).toBe('not_compared')
  // Another tag that stayed is compared as always.
  expect(computeVerdict({ ...law(['economy', 1]), tag_left_out: true }, { economy: view(2) }).kind).toBe('positive')
  expect(computeVerdict(law(['economy', 1]), {}).kind).toBe('no_view')
  expect(computeVerdict(law(['economy', 1]), { economy: view(0) }).kind).toBe('neutral')
})

it('calls a law mixed only when topics pull in both directions', () => {
  const l = law(['economy', 1], ['welfare', 2])
  // A view in the middle does not dilute the one that counts.
  expect(computeVerdict(l, { economy: view(1), welfare: view(0) })).toMatchObject({ kind: 'positive', score: 0.5 })
  expect(computeVerdict(l, { economy: view(2), welfare: view(-1) }).kind).toBe('mixed')
})

it('accounts for every analysed law, whatever the views', () => {
  const laws = [
    law(), law(['economy', 2]), law(['economy', -1]), law(['welfare', 1]), law(['economy', 1], ['welfare', -1]),
    law(['environment', 1]), { ...law(), tag_left_out: true }, { analyzed_at: null, tags: [] },
  ]
  for (const economy of [-2, -1, 0, 1, 2]) {
    for (const welfare of [-2, 0, 1]) {
      const views = { economy: view(economy), welfare: view(welfare) }
      const { analysed, counts } = countOutcomes(laws.map((l) => computeVerdict(l, views)))
      expect(analysed).toBe(7)
      expect(counts).toMatchObject({ no_impact: 1, not_compared: 1 })
      expect(Object.values(counts).reduce((a, b) => a + b)).toBe(analysed)
    }
  }
})
