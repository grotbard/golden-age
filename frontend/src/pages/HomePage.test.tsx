import { expect, it } from 'vitest'
import type { Law, Positions } from '../lib/types'
import { render } from '../test/render'
import { HomePage } from './HomePage'

const law = (analyzed_at: string | null): Law => ({
  id: 1, title: 'חוק לדוגמה', term: 25, repeal: null, committee: null, published_at: null, analyzed_at, tags: [{ axis: 'economy', direction: 1 }],
})

/** `laws` is undefined while loading. */
const home = (positions: Positions | null, laws?: Law[]) =>
  render(<HomePage />, '/', positions, [
    [['axes'], []], [['summaries'], {}], [['example'], null], ...(laws ? [[['laws'], laws] as [string[], Law[]]] : []),
  ])
const VIEWS = { economy: { position: 2, importance: 1 } }
const INVITE = 'לשאלון: עשר שאלות'
const NOTHING = 'עוד לא ניתחנו אף חוק'

it('invites a visitor who has not answered', () => {
  expect(home(null, [law(null)])).toContain(INVITE)
})

it('confirms saved answers when no law is analysed, instead of asking again', () => {
  const page = home(VIEWS, [law(null)])
  expect(page).toContain('העמדות שלך נשמרו')
  expect(page).toContain(NOTHING)
  expect(page).toContain('href="/laws"')
  expect(page).toContain('href="/views"')
  expect(page).not.toContain(INVITE)
})

it('does not claim nothing is analysed before the laws have loaded', () => {
  const page = home(VIEWS)
  expect(page).not.toContain(NOTHING)
  expect(page).not.toContain(INVITE)
})

it('shows the result once a law is analysed', () => {
  expect(home(VIEWS, [law('2026-01-01')])).toContain('מול העמדות שלך')
})

it('counts repealed laws apart from the rest', () => {
  const repeal: Law['repeal'] = {
    effective_on: '2026-12-13', basis: 'ai', source_url: 'https://x', repealing: { id: 9, title: 'חוק (ביטול)', published_at: null },
  }
  const page = home(VIEWS, [law('2026-01-01'), { ...law('2026-01-01'), id: 2 }, { ...law('2026-01-01'), id: 3, repeal }])
  expect(page).toContain('חוקים שלא מצאנו שבוטלו (2)')
  expect(page).toContain('חוקים שבוטלו (1)')
  expect(page).toContain('3 חוקים')
  expect(page.split('ייתכן שחלקם שונו, בוטלו או פקעו מאז.').length - 1).toBe(1)
  expect(page).not.toContain('בתוקף')
})
