import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { NOT_REVIEWED } from '../components/Notes'
import { formatDate } from '../lib/format'
import type { LawDetail, Positions } from '../lib/types'
import { render } from '../test/render'
import { LawPage } from './LawPage'

const AXIS = { key: 'economy', name: 'כלכלה', negative_pole: 'א', positive_pole: 'ב', statement: '', statement_sign: 1 }
const LAW: LawDetail = {
  id: 7, title: 'חוק לדוגמה', term: 25, repeal: null, repeals: [], domains: [], validity: null, committee: null, initiative: null, published_at: null, source_url: 'https://x', documents: [],
  official_summary: 'תקציר', plain_summary: 'בקיצור', analyzed_at: '2026-01-01T10:00:00Z', analysis_model: 'm', analysis_partial: false,
  tags: [{ axis: 'economy', direction: 2, explanation: 'הסבר', quote: 'תקציר' }],
}
const page = (law: Partial<LawDetail>, positions: Positions | null) =>
  render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/7', positions, [
    [['axes'], [AXIS]], [['law', '7'], { ...LAW, ...law }],
  ])
const VIEWS = { economy: { position: 2, importance: 1 } }

it.each([
  ['with a verdict', LAW, VIEWS, 1],
  ['with AI text but no verdict', LAW, null, 1],
  ['when the law has no tag', { ...LAW, tags: [] }, null, 1],
  ['when the law has no tag, with views', { ...LAW, tags: [] }, VIEWS, 1],
  ['when nothing was analysed', { ...LAW, tags: [], plain_summary: null, analyzed_at: null }, VIEWS, 0],
])('says the analysis was not reviewed exactly once: %s', (_, law, views, times) => {
  expect(page(law, views).split(NOT_REVIEWED).length - 1).toBe(times)
})

it('says it beside the verdict when there is one', () => {
  const html = page({}, VIEWS)
  expect(html.indexOf(NOT_REVIEWED)).toBeGreaterThan(html.indexOf('מה זה אומר לגביך'))
  expect(html.indexOf(NOT_REVIEWED)).toBeLessThan(html.indexOf('שני צדדים של אותו חוק'))
})

const REPEAL = {
  effective_on: '2026-07-28', basis: 'ai' as const, source_url: 'https://x/9.pdf',
  repealing: { id: 9, title: 'חוק לדוגמה (ביטול), התשפ"ז-2026', published_at: '2026-12-19T22:00:00Z' },
}
const BY_AI = 'הביטול זוהה בבינה מלאכותית וטרם אושר בידי אדם.'

it('says first that a law was repealed, from when and by which law', () => {
  const html = page({ repeal: REPEAL }, VIEWS)
  expect(html.indexOf('החוק בוטל')).toBeLessThan(html.indexOf('<h1'))
  expect(html).toContain(`הביטול חל מ־${formatDate('2026-07-28')} ופורסם ב־${formatDate('2026-12-20')}`)
  expect(html).toContain('href="/laws/9"')
  expect(html).toContain(BY_AI)
})

it('drops the AI sentence once a person has confirmed the repeal', () => {
  const html = page({ repeal: { ...REPEAL, basis: 'person' } }, VIEWS)
  expect(html).toContain('החוק בוטל')
  expect(html).not.toContain(BY_AI)
})

it('links a repealing law to the law it repealed', () => {
  const html = page({ repeals: [{ effective_on: '2026-12-13', basis: 'ai', decision: { id: 3, title: 'חוק ישן', published_at: null } }] }, null)
  expect(html).toContain('href="/laws/3"')
  expect(html).toContain(`בוטל החל מ־${formatDate('2026-12-13')}`)
  expect(html).not.toContain('החוק בוטל<')
})

it('says nothing about repeal on other laws', () => {
  expect(page({}, VIEWS)).not.toContain('בוטל')
})

const NOW = ['מה משתנה', 'מה זה אומר לגביך', 'לאן החוק מזיז את המצב']
const THEN = ['מה החוק שינה כשהתקבל', 'החוק כפי שהתקבל, מול העמדות שלך', 'לאן החוק הזיז את המצב כשהתקבל', 'הניתוח מתאר את החוק לפני שבוטל.']

it.each([
  ['with views', {}, VIEWS],
  ['without views', {}, null],
  ['touching no topic', { tags: [] }, VIEWS],
  ['not analysed', { tags: [], plain_summary: null, analyzed_at: null }, VIEWS],
])('describes a repealed law in the past, and only a repealed one: %s', (_, law, views) => {
  const [repealed, other] = [page({ ...law, repeal: REPEAL }, views), page(law, views)]
  for (const text of NOW) expect(repealed).not.toContain(text)
  for (const text of THEN) expect(other).not.toContain(text)
  expect(repealed).toContain(THEN[0])
  // Each present-tense line on the usual page has its past-tense one.
  NOW.forEach((text, i) => expect(repealed.includes(THEN[i])).toBe(other.includes(text)))
  expect(repealed.includes(THEN[3])).toBe(repealed.includes(THEN[1]))
})

it('leads with what a repealing law repeals, not with a missing summary', () => {
  const html = page({
    plain_summary: null, official_summary: null, analyzed_at: null, tags: [],
    repeals: [{ effective_on: '2026-12-13', basis: 'ai', decision: { id: 3, title: 'חוק ישן', published_at: null } }],
  }, null)
  expect(html).not.toContain('עוד אין תקציר לחוק הזה')
  expect(html.indexOf('מה החוק מבטל')).toBeLessThan(html.indexOf('הכנסת עוד לא פרסמה תקציר'))
  expect(html).toContain('href="/laws/3"')
})

it.each([
  ['nothing', {}, null],
  ['a text', { text_corrected: true }, 'חלק מהטקסט תוקן אחרי בדיקה נוספת, גם היא בבינה מלאכותית.'],
  ['a tag', { left_out_axes: ['economy'] }, 'תגית הכיוון בתחום „כלכלה” הוסרה אחרי בדיקה נוספת, גם היא בבינה מלאכותית.'],
  ['both', { text_corrected: true, left_out_axes: ['economy'] }, 'חלק מהטקסט תוקן, ותגית הכיוון בתחום „כלכלה” הוסרה אחרי בדיקה נוספת, גם היא בבינה מלאכותית.'],
])('says what we corrected in the words of the AI, and that no person did: %s', (_, law, says) => {
  const html = page(law, null)
  expect(html).toContain('הטקסט נכתב בבינה מלאכותית')
  expect(html).toContain(NOT_REVIEWED)
  if (says) expect(html).toContain(says)
  else expect(html).not.toContain('אחרי בדיקה נוספת')
})

const NO_DIRECTION = 'לא מצאנו לחוק הזה כיוון באף אחד מנושאי השאלון, ולכן אין כאן השוואה לעמדות.'

it.each([
  ['the AI gave none', {}],
  ['we left out its only one', { left_out_axes: ['economy'] }],
])('says of an analysed law without a tag only that we found no direction: %s', (_, law) => {
  for (const views of [null, VIEWS]) expect(page({ tags: [], ...law }, views)).toContain(NO_DIRECTION)
  expect(page({}, VIEWS)).not.toContain(NO_DIRECTION)
})

it("doesn't say it of a law that wasn't analysed", () => {
  const html = page({ tags: [], plain_summary: null, analyzed_at: null }, VIEWS)
  expect(html).not.toContain(NO_DIRECTION)
  expect(html).toContain('עוד לא ניתחנו את החוק הזה, ולכן אין כאן השוואה לעמדות.')
})

const BILL_TEXT = { title: 'הצעת חוק לקריאה השנייה והשלישית', format: 'PDF', url: 'https://x/2.pdf' }
const NO_DATE_YET = 'תאריך הפרסום עוד לא נמצא במאגר של הכנסת'

it('says that a law was published only when its date is known', () => {
  const html = page({ documents: [BILL_TEXT], published_at: '2026-12-20T22:00:00Z' }, null)
  const path = html.slice(html.indexOf('הדרך בכנסת'))
  expect(path).toContain('פורסם כחוק')
  expect(path).toContain(formatDate('2026-12-20T22:00:00Z'))
  expect(html).not.toContain('התקבל בקריאה השלישית')
  expect(html).not.toContain(NO_DATE_YET)
})

it('says of a law without a date only that it passed, and that the date was not found yet', () => {
  const html = page({ documents: [BILL_TEXT], published_at: null }, null)
  const path = html.slice(html.indexOf('הדרך בכנסת'))
  expect(path.indexOf('התקבל בקריאה השלישית')).toBeGreaterThan(path.indexOf('קריאה שנייה ושלישית'))
  expect(path).toContain(NO_DATE_YET)
  expect(html).not.toContain('פורסם')
})

it('gives the day of a repeal alone when the repealing law has no publication date', () => {
  const html = page({ repeal: { ...REPEAL, repealing: { ...REPEAL.repealing, published_at: null } } }, VIEWS)
  expect(html).toContain(`החל מ־${formatDate('2026-07-28')}.`)
  expect(html).not.toContain('ופורסם ב־')
})
