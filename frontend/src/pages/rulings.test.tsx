import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { LawRow } from '../components/LawRow'
import { countChains } from '../lib/chains'
import { formatDate } from '../lib/format'
import type { Law, LawDetail, Ruling, Validity } from '../lib/types'
import { countRows } from '../lib/useRows'
import { groupOf } from '../lib/validity'
import { render } from '../test/render'
import { HomePage } from './HomePage'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'

const RULING: Ruling = { case_number: '41953-07-26', ruled_on: '2026-09-03', effect: 'void', source_url: 'https://court.test/x', basis: 'ai' }
const ENDED: Validity = {
  scope: 'whole', valid_until: '2025-11-30', at_latest: false, source: 'summary', law_url: null, summary_changed: false, basis: 'ai',
  extended_by: null, extended_until: null, followed_by: null, outcome: null, followed_until: null, followed_at_latest: false, next_id: null, next_step: null,
}
const REPEAL: Law['repeal'] = { effective_on: '2026-12-16', basis: 'ai', source_url: 'https://x', repealing: { id: 9, title: 'חוק מבטל', published_at: null } }
const law = (more: Partial<Law> = {}): Law => ({
  id: 7, title: 'חוק לדוגמה', term: 25, committee: null, published_at: null, analyzed_at: '2025-01-01',
  tags: [{ axis: 'economy', direction: 1 }], repeal: null, repeals: [], domains: [], validity: ENDED, rulings: [RULING], ...more,
})
const VIEWS = { economy: { position: 2, importance: 1 } }
const text = (html: string) => html.replace(/<[^>]+>/g, '')
const row = (l: Law) => render(<LawRow law={l} verdict={{ kind: 'positive', score: 1, contributions: [] }} summaries={{}} />, '/laws', null, [])
const page = (more: Partial<LawDetail> = {}) =>
  render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/7', VIEWS, [[['axes'], []], [['law', '7'], {
    ...law(), official_summary: 'תקציר', plain_summary: null, initiative: null, source_url: 'https://x', documents: [],
    analysis_model: 'm', analysis_partial: false, tags: [], validity: { ...ENDED, quote: 'עד', summary_until: null }, ...more,
  }]])
const BY_AI = 'פסק הדין נקרא בבינה מלאכותית וטרם נבדק בידי אדם.'

it('says it first on the page, instead of the end date', () => {
  const html = page()
  expect(text(html)).toContain(`בג״ץ הורה על בטלות החוק הזה ב־${formatDate('2026-09-03')} (בג״ץ 41953-07-26).`)
  expect(html).toContain('href="https://court.test/x"')
  expect(html).toContain(BY_AI)
  expect(html.indexOf('הורה על בטלות')).toBeLessThan(html.indexOf('<h1'))
  expect(html).not.toContain('תוקף החוק היה')
  expect(html).not.toContain('ייתכן שהוארך')
  expect(html).toContain('לפני שנפסל בבג״ץ')
})

it('says it before the verdict and the title in lists', () => {
  const html = row(law())
  const order = ['נפסל בבג״ץ', 'מתקרב לעמדות שלך', 'חוק לדוגמה'].map((t) => html.indexOf(t))
  expect(order[0]).toBeGreaterThan(-1)
  expect(order).toEqual([...order].sort((a, b) => a - b))
  expect(html).toContain(BY_AI)
  expect(html).not.toContain('ייתכן שהוארך')
  expect(row(law({ rulings: [{ ...RULING, basis: 'person' }] }))).not.toContain(BY_AI)
})

it('leaves the end date of a law that was not voided whole', () => {
  const partly = law({ rulings: [{ ...RULING, effect: 'partly_void' }] })
  expect(groupOf(partly)).toBe('past_date')
  expect(row(partly)).toContain('ייתכן שהוארך')
  expect(row(partly)).not.toContain('נפסל')
})

it('counts void laws in a group of their own', () => {
  expect(groupOf(law())).toBe('void')
  expect(groupOf(law({ repeal: REPEAL }))).toBe('void')
  const laws = [law({ id: 1 }), law({ id: 2, rulings: [], validity: null }), law({ id: 3, rulings: [], repeal: REPEAL })]
  const c = countRows(laws.map((l) => ({ law: l, verdict: { kind: 'positive', score: 1, contributions: [] } })))
  expect([c.standing, c.voided, c.repealed, c.pastDate, c.analysed]).toEqual([1, 1, 1, 0, 3])
  const home = text(render(<HomePage />, '/', VIEWS, [[['axes'], []], [['summaries'], {}], [['example'], null], [['laws'], laws]]))
  expect(home).toContain('חוקים שנפסלו בבג״ץ (1)')
  expect(home).toContain('חוקים שבוטלו (1)')
})

it('counts a chain by a void last law, and does not guess when one in the middle is void', () => {
  const link = (next_id: number | null): Partial<Law> => ({ validity: { ...ENDED, next_id, next_step: next_id ? 'extended' : null } })
  const groups = (...laws: Law[]) => Object.fromEntries(countChains(laws).groups)
  expect(groups(law({ id: 1, rulings: [], ...link(2) }), law({ id: 2 }))).toEqual({ 1: 'continued', 2: 'void' })
  expect(groups(law({ id: 1, ...link(2) }), law({ id: 2, rulings: [], validity: null }))).toEqual({ 1: 'void', 2: 'standing' })
})

it('filters the list by them', () => {
  const laws = [law(), law({ id: 8, title: 'חוק אחר', rulings: [], validity: null })]
  const html = render(<LawsPage />, '/laws?void=1', null, [[['axes'], []], [['summaries'], {}], [['laws'], laws]])
  expect(html).toContain('חוקים שנפסלו')
  expect(html).toContain('חוק לדוגמה')
  expect(html).not.toContain('חוק אחר')
})

it('says when a law was repealed before it started', () => {
  const said = 'החוק בוטל לפני שנכנס לתוקף.'
  const early = { ...REPEAL!, before_start: true }
  expect(row(law({ rulings: [], repeal: early }))).toContain(said)
  expect(page({ rulings: [], repeal: early })).toContain(said)
  expect(row(law({ rulings: [], repeal: REPEAL }))).not.toContain(said)
})
