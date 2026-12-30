import { expect, it } from 'vitest'
import type { Law, Positions } from '../lib/types'
import { render } from '../test/render'
import { HomePage } from './HomePage'

const law = (analyzed_at: string | null): Law => ({
  id: 1, title: 'חוק לדוגמה', term: 25, repeal: null, repeals: [], domains: [], validity: null, committee: null, published_at: null, analyzed_at, tags: [{ axis: 'economy', direction: 1 }],
})

/** `laws` is undefined while loading. */
const home = (positions: Positions | null, laws?: Law[], summaries = {}) =>
  render(<HomePage />, '/', positions, [
    [['axes'], []], [['summaries'], summaries], [['example'], null], ...(laws ? [[['laws'], laws] as [string[], Law[]]] : []),
  ])
const VIEWS = { economy: { position: 2, importance: 1 } }
const INVITE = 'לשאלון: עשר שאלות'
const NOTHING = 'עוד לא ניתחנו אף חוק'

it('invites a visitor who has not answered', () => {
  expect(home(null, [law(null)])).toContain(INVITE)
})

it('says the slogan on two lines of one heading, and doesn\'t promise an answer for every law', () => {
  const page = home(null, [law(null)])
  expect(page.match(/<h1[^>]*>(.*?)<\/h1>/g)).toEqual(['<h1 class="text-display">הם החליטו. <br/>תורך לדעת.</h1>'])
  expect(page).toContain('מה חוקים של הכנסת משנים בפועל')
  expect(page).not.toContain('כל חוק של הכנסת')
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
  expect(page).toContain('חוקים שלא מצאנו שבוטלו או הסתיימו (2)')
  expect(page).toContain('חוקים שבוטלו (1)')
  expect(page).toContain('זה כולל רק את 3 החוקים שניתחנו עד עכשיו. הם')
  expect(page.split('ייתכן שחלקם שונו, בוטלו או פקעו מאז.').length - 1).toBe(1)
  expect(page).not.toContain('בתוקף')
})

it('counts analysed laws without a tag as without a direction, and leaves out those not analysed', () => {
  const none = { ...law('2026-01-01'), tags: [] }
  const page = home(VIEWS, [law('2026-01-01'), { ...none, id: 2 }, { ...none, id: 3 }, { ...law(null), tags: [], id: 4 }])
  expect(page.replace(/<[^>]+>/g, '|')).toMatch(/לא מצאנו כיוון בנושאי השאלון\|+2\|/)
  expect(page).toContain('חוקים שלא מצאנו שבוטלו או הסתיימו (3)')
})

it('counts a chain once, and links to the laws that are not counted', () => {
  const validity: Law['validity'] = {
    scope: 'whole', valid_until: null, at_latest: false, source: 'summary', law_url: null, summary_changed: false, basis: 'ai', extended_by: null, extended_until: null,
    followed_by: null, outcome: null, followed_until: null, followed_at_latest: false, next_id: 2, next_step: 'extended',
  }
  const chain = [{ ...law('2026-01-01'), validity }, { ...law('2026-01-01'), id: 2, validity: { ...validity, next_id: 3 } }]
  const page = home(VIEWS, [...chain, { ...law('2026-01-01'), id: 3 }])
  expect(page).toContain('חוקים שלא מצאנו שבוטלו או הסתיימו (1)')
  expect(page).toContain('חוקים מהסדרים שכבר נספרו (2)')
  expect(page).toContain('href="/laws?continued=1"')
  expect(page).toContain('הסדר שהוארך כמה פעמים, או שהפך לקבוע, נספר פעם אחת.')
  expect(page).not.toContain('שעוד לא ניתחנו')
  expect(home(VIEWS, [...chain, { ...law(null), id: 3 }])).toContain('חוק אחד שנספר הוארך או הפך לקבוע בחוק מאוחר יותר שעוד לא ניתחנו.')
})

it('speaks of one analysed law in the singular', () => {
  expect(home(VIEWS, [law('2026-01-01')])).toContain('זה כולל רק את החוק היחיד שניתחנו עד עכשיו. הוא')
})

it('shows a repealing law among the latest, and not among those waiting for a summary', () => {
  const repealing: Law = {
    ...law(null), id: 7, title: 'שם שלא מזכיר ביטול',
    repeals: [{ effective_on: '2026-12-13', basis: 'ai', decision: { id: 3, title: "חוק בתי המשפט (תיקון מס' 105), התשפ\"ה-2025", published_at: null } }],
  }
  const page = home(null, [repealing, { ...law(null), id: 8, title: 'חוק בלי תקציר' }])
  expect(page).toContain('שם שלא מזכיר ביטול')
  expect(page).toContain('מבטל את <a class="link" href="/laws/3">התיקון לחוק בתי המשפט</a>')
  expect(page).toContain('הביטול זוהה בבינה מלאכותית וטרם אושר בידי אדם.')
  expect(page).not.toContain('חוק בלי תקציר')
  expect(page).toContain('עוד חוק אחד ממתין לתקציר')
})
