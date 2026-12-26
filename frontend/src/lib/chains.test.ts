import { expect, it } from 'vitest'
import { countChains } from './chains'
import type { Law, Validity } from './types'

const TODAY = '2026-12-26'
const REF = { id: 99, title: 'חוק', published_at: null }
const REPEAL: Law['repeal'] = { effective_on: '2026-01-01', basis: 'ai', source_url: 'x', repealing: REF }

/** Analysed and touching a topic, unless told otherwise. `to`: the next law in the chain. */
const law = (id: number, to: number | null = null, validity: Partial<Validity> | null = {}, more: Partial<Law> = {}): Law => ({
  id, title: `חוק ${id}`, term: 25, committee: null, published_at: null, analyzed_at: '2026-01-01',
  tags: [{ axis: 'economy', direction: 1 }], repeal: null, repeals: [], domains: [],
  validity: validity && {
    scope: 'whole', valid_until: '2027-12-31', at_latest: false, source: 'summary', law_url: null, summary_changed: false, basis: 'ai',
    extended_by: null, extended_until: null, followed_by: null, outcome: null, followed_until: null, followed_at_latest: false,
    next_id: to, next_step: to ? 'extended' : null, ...validity,
  },
  ...more,
})
const groups = (...laws: Law[]) => Object.fromEntries(countChains(laws, TODAY).groups)
const NO_TOPIC = { tags: [] }
const NOT_ANALYSED = { analyzed_at: null, tags: [] }
const PAST = { valid_until: '2024-01-01', extended_by: REF, extended_until: '2025-01-01' }

it('counts a chain once, by its last law', () => {
  expect(groups(law(3), law(2, 3), law(1, 2), law(4))).toEqual({ 1: 'continued', 2: 'continued', 3: 'standing', 4: 'standing' })
})

it('goes back to the last law that touches a topic, or else takes the last analysed one', () => {
  expect(groups(law(1, 2), law(2, 3), law(3, null, {}, NO_TOPIC))).toEqual({ 1: 'continued', 2: 'standing', 3: 'continued' })
  expect(groups(law(1, 2, {}, NO_TOPIC), law(2, 3, {}, NO_TOPIC), law(3, null, {}, NO_TOPIC)))
    .toEqual({ 1: 'continued', 2: 'continued', 3: 'standing' })
})

it('says when the last law of a chain is not analysed', () => {
  const { groups, lastNotAnalysed } = countChains([law(1, 2), law(2, 3), law(3, null, {}, NOT_ANALYSED)], TODAY)
  expect([Object.fromEntries(groups), lastNotAnalysed]).toEqual([{ 1: 'continued', 2: 'standing' }, 1])
  expect(countChains([law(1, 2), law(2)], TODAY).lastNotAnalysed).toBe(0)
  expect(countChains([law(1, 2, {}, NOT_ANALYSED), law(2, null, {}, NOT_ANALYSED)], TODAY)).toMatchObject({ lastNotAnalysed: 0 })
})

it('puts a chain past its last date in that group once', () => {
  expect(groups(law(1, 2, PAST), law(2, null, { valid_until: '2025-01-01' }))).toEqual({ 1: 'continued', 2: 'past_date' })
  expect(groups(law(1, 2, PAST), law(2, null, { valid_until: '2025-01-01' }, NO_TOPIC))).toEqual({ 1: 'past_date', 2: 'continued' })
})

it('counts a chain made permanent like any other law', () => {
  for (const outcome of ['permanent', 'permanent_changed', 'permanent_identical'] as const) {
    const made = { ...PAST, followed_by: REF, outcome }
    const chain = [law(1, 2, made), law(2, 3, { ...made, next_step: outcome })]
    // The last law isn't temporary itself.
    expect(groups(...chain, law(3, null, null))).toEqual({ 1: 'continued', 2: 'continued', 3: 'standing' })
    expect(groups(...chain, law(3, null, null, NO_TOPIC))).toEqual({ 1: 'continued', 2: 'standing', 3: 'continued' })
  }
})

it('counts a new or similar arrangement as another law', () => {
  for (const next_step of ['renewed', 'replaced'] as const)
    expect(groups(law(1, 2, PAST), law(2, 3, { valid_until: '2025-01-01', next_step }), law(3)))
      .toEqual({ 1: 'continued', 2: 'past_date', 3: 'standing' })
})

it('counts a chain whose last law was repealed with the repealed ones', () => {
  expect(groups(law(1, 2), law(2, null, {}, { repeal: REPEAL }))).toEqual({ 1: 'continued', 2: 'repealed' })
  expect(groups(law(1, 2), law(2, null, {}, { repeal: REPEAL, ...NOT_ANALYSED }))).toEqual({ 1: 'repealed' })
})

it('does not guess when a law in the middle was repealed', () => {
  expect(groups(law(1, 2, {}, { repeal: REPEAL }), law(2))).toEqual({ 1: 'repealed', 2: 'standing' })
})

it('counts an earlier law by itself when only a part of it was temporary', () => {
  const part = { scope: 'part' } as const
  expect(groups(law(1, 2, part), law(2, 3), law(3, 4, part), law(4))).toEqual({ 1: 'standing', 2: 'continued', 3: 'standing', 4: 'standing' })
  expect(groups(law(1, 2), law(2, null, part))).toEqual({ 1: 'continued', 2: 'standing' })
})

it('counts a law that ends two chains once, or each chain by its own law', () => {
  const two = [law(1, 2), law(2, 5), law(3, 4), law(4, 5)]
  expect(groups(...two, law(5))).toEqual({ 1: 'continued', 2: 'continued', 3: 'continued', 4: 'continued', 5: 'standing' })
  expect(groups(...two, law(5, null, {}, NO_TOPIC))).toEqual({ 1: 'continued', 2: 'standing', 3: 'continued', 4: 'standing', 5: 'continued' })
  expect(countChains([...two, law(5, null, {}, NOT_ANALYSED)], TODAY).lastNotAnalysed).toBe(2)
})

it('ignores a next law that is not in the list', () => {
  expect(groups(law(1, 77))).toEqual({ 1: 'standing' })
})
