import { expect, it } from 'vitest'
import { computeVerdict } from './verdict'

const law = (...tags: [string, number][]) => ({
  analyzed_at: '2026-01-01',
  tags: tags.map(([axis, direction]) => ({ axis, direction, explanation: '', quote: '' })),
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
  expect(computeVerdict(law(['economy', 1]), {}).kind).toBe('no_view')
  expect(computeVerdict(law(['economy', 1]), { economy: view(0) }).kind).toBe('mixed')
})
