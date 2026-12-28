import { expect, it } from 'vitest'
import type { Law } from '../lib/types'
import { render } from '../test/render'
import { Checked } from './Checked'
import { OpenQuestionsBanner, OpenQuestionsLabel } from './OpenQuestions'

const law: Law = {
  id: 1, title: 'חוק א', term: 25, committee: null, published_at: null, analyzed_at: null, tags: [], repeal: null, repeals: [], domains: [], validity: null,
}
const later = { id: 9, title: '//evil.example (ביטול)', published_at: null }
const both = (more: Partial<Law>) => [OpenQuestionsLabel, OpenQuestionsBanner].map((Part) => render(<Part law={{ ...law, ...more }} />, '/', null, []))

it('says nothing about a law with nothing open', () => {
  for (const html of both({ awaiting_check: false, missing: false, maybe_repealed_by: null, analysis_removed: false })) expect(html).toBe('')
})

it('says what is open, in a row and on the page', () => {
  for (const html of both({ awaiting_check: true })) expect(html).toContain('החוק חדש באתר, ועוד לא בדקנו אם הוא מבטל חוק אחר או מוגבל בזמן.')
  for (const html of both({ missing: true })) expect(html).toContain('החוק לא מופיע כרגע במאגר הפתוח של הכנסת.')
  for (const html of both({ analysis_removed: true })) expect(html).toContain('התקציר הרשמי השתנה, והחוק ינותח מחדש.')
})

it('links to a later law by its id, never by its name, and leaves the notice to a recorded repeal', () => {
  for (const html of both({ maybe_repealed_by: later })) {
    expect(html).toContain('עוד לא בדקנו מה הוא מבטל')
    expect([...html.matchAll(/href="([^"]*)"/g)].map((m) => m[1])).toEqual(['/laws/9'])
  }
  const repeal = { effective_on: '2026-01-01', basis: 'ai' as const, source_url: 'https://x', repealing: later }
  for (const html of both({ maybe_repealed_by: later, repeal })) expect(html).toBe('')
})

it('says in the footer when the laws were checked, in Israeli time', () => {
  const footer = (at: string | null, stale: boolean) => render(<Checked />, '/', null, [[['checked'], { at, stale }]])
  expect(footer('2026-12-26T22:30:00Z', false)).toContain('החוקים מהכנסת ה־25 ואילך נבדקו מול המאגר של הכנסת ב־27 בדצמ׳ 2026, בשעה 00:30.')
  expect(footer('2026-12-24T10:00:00Z', true)).toContain('החוקים מהכנסת ה־25 ואילך נבדקו לאחרונה מול המאגר של הכנסת ב־24 בדצמ׳ 2026, בשעה 12:00. ייתכן שחסרים חוקים חדשים.')
  expect(footer(null, false)).toBe('')
})
