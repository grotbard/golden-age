import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { LawRow } from '../components/LawRow'
import type { Basis, Law } from '../lib/types'
import { render } from '../test/render'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
import { LegislatorPage } from './LegislatorPage'

const law = (id: number, title: string, term = 25, more: Partial<Law> = {}): Law => ({
  id, title, term, committee: null, published_at: '2024-01-01T00:00:00Z', analyzed_at: null, tags: [], repeal: null, repeals: [], domains: [], validity: null, ...more,
})
const laws = [law(1, 'חוק-יסוד: הכנסת', 3), law(2, "חוק-יסוד: השפיטה (תיקון מס' 4)"), law(3, 'חוק יסודות המשפט, התש"ם-1980', 9), law(4, 'חוק לדוגמה')]
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
const list = (query = '', all = laws) => text(render(<LawsPage />, `/laws${query}`, null, [[['laws'], all], [['axes'], []], [['summaries'], {}]]))
const page = (title: string, basis?: Basis) => text(render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/1', null, [[['axes'], []], [['law', '1'], {
  ...law(1, title), plain_summary: null, official_summary: 'קובע דבר.', initiative: null, source_url: 'https://x', documents: [], analysis_model: null, analysis_partial: false,
  ...(basis && { repeal: { effective_on: '2026-12-13', basis, source_url: 'https://x', repealing: law(9, 'חוק (ביטול)') } }),
}]]))

it('filters by Basic Laws, with their number, together with the other filters', () => {
  expect(list()).toContain('סוג ומצב חוקי יסוד 2')
  expect(list('?basic=1')).toMatch(/ 2 חוקים .*השפיטה/)
  expect(list('?basic=1')).not.toMatch(/יסודות המשפט|חוק לדוגמה/)
  expect(list('?basic=1&knesset=3')).toContain('חוק אחד')
  expect(list('?basic=1&q=השפיטה')).not.toContain('חוק-יסוד: הכנסת')
  expect(list('?basic=1&q=לדוגמה')).toContain('יחד עם שאר הסינון')
  expect(list('', laws.slice(2))).not.toContain('חוקי יסוד')
})

it('says above the list what its number is not', () => {
  expect(list()).toContain('כולל תיקונים לחוקים קיימים והארכות תוקף. זה לא מספר החוקים שבתוקף היום.')
})

it('explains the label on the page of the law', () => {
  const means = 'חוקי היסוד הם פרקי החוקה של ישראל, ומעמדם גבוה ממעמד של חוק רגיל.'
  expect(page('חוק-יסוד: הכנסת')).toContain(`חוק יסוד ${means}`)
  expect(page('חוק-יסוד: הכנסת (תיקון)')).toContain(`תיקון לחוק יסוד החוק הזה משנה חוק יסוד. ${means}`)
  expect(page('חוק יסודות המשפט, התש"ם-1980')).not.toContain('פרקי החוקה')
})

it("labels them in a member's votes", () => {
  const member = {
    id: 5, first_name: 'דנה', last_name: 'כהן', factions: [], service: [], replaced: [], roles: [], checked_on: null, covered: true, totals: { for: 2, against: 0, abstained: 0, present: 0, recorded: 2 },
    votes: [laws[1], laws[3]].map((l) => ({ law_id: l.id, title: l.title, date: '2024-01-01', result: 'for' })),
  }
  const html = text(render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, '/legislators/5', null, [[['legislator', '5'], member], [['laws'], laws], [['axes'], []]]))
  expect(html.split('תיקון לחוק יסוד')).toHaveLength(2)
})

it('says who checked a repeal', () => {
  expect(page('חוק', 'ai')).toContain('הביטול זוהה בבינה מלאכותית וטרם אושר בידי אדם.')
  const checked = page('חוק', 'ai_checked')
  expect(checked).toContain('בינה מלאכותית בדקה את הביטול מול הנוסח הרשמי ומול דיווחים בתקשורת.')
  expect(checked).not.toContain('טרם אושר')
  expect(page('חוק', 'person')).not.toMatch(/טרם אושר|בדקה את הביטול/)
})

it('never labels a void amendment without saying that it was struck down', () => {
  const rulings: Law['rulings'] = [{ case_number: '5658/23', ruled_on: '2024-01-01', effect: 'void', source_url: 'https://x', basis: 'ai' }]
  const html = render(<LawRow law={law(1, "חוק-יסוד: השפיטה (תיקון מס' 3)", 25, { rulings })} verdict={{ kind: 'not_analyzed', score: 0, contributions: [] }} summaries={{}} />, '/laws', null, [])
  expect(html).toContain('תיקון לחוק יסוד')
  expect(html.indexOf('נפסל בבג״ץ')).toBeGreaterThan(-1)
  expect(html.indexOf('נפסל בבג״ץ')).toBeLessThan(html.indexOf('תיקון לחוק יסוד'))
})
