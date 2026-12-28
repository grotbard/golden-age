import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { OLDER_IN_LIST, OLDER_NOT_CHECKED } from '../lib/covered'
import type { Law, LawDetail, OfficialStatus } from '../lib/types'
import { countRows } from '../lib/useRows'
import { render } from '../test/render'
import { HomePage } from './HomePage'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
import { MethodPage } from './MethodPage'

const law = (id: number, term: number, more: Partial<Law> = {}): Law => ({
  id, title: `חוק מספר ${id}`, term, committee: null, published_at: `${1997 + term}-01-01T00:00:00Z`, analyzed_at: null, tags: [],
  repeal: null, repeals: [], domains: [], validity: null, ...more,
})
const text = (html: string) => html.replace(/<[^>]+>/g, '')
const laws = [law(1, 26), law(2, 25), law(3, 20), law(4, 1)]
const list = (search = '', all = laws, summaries: object = { 2: { official: 'תקציר' } }) =>
  render(<LawsPage />, `/laws${search}`, null, [[['laws'], all], [['axes'], []], [['summaries'], summaries]])
const page = (more: Partial<LawDetail>) => text(render(<Routes><Route path="/laws/:id" element={<LawPage />} /></Routes>, '/laws/3', null, [[['axes'], []], [['law', '3'], {
  ...law(3, 20), validity: null, tags: [], plain_summary: null, official_summary: null, initiative: null, source_url: 'https://x', documents: [],
  analysis_model: null, analysis_partial: false, ...more,
}]]))

it('shows our explanation where there is no summary, and says that it is ours', () => {
  const our_explanation = {
    said: 'החוק קבע דבר.', since: 'ב-1960 הוא שונה.', what_is_left: false, checked_on: '2026-12-28',
    sources: [{ year: 1949, url: 'https://a' }, { year: 1995, url: 'https://b' }, { year: 1995, url: 'https://c' }],
  }
  const ours = page({ explained: true, our_explanation })
  const label = 'ההסבר נכתב ונבדק בבינה מלאכותית לפי נוסח החוק, ב־28 בדצמבר 2026. הוא אינו תקציר רשמי של הכנסת.'
  expect(ours.indexOf(label)).toBeGreaterThan(ours.indexOf('מה החוק קבע'))
  expect(ours.indexOf('החוק קבע דבר.')).toBeGreaterThan(ours.indexOf(label))
  expect(ours).toContain('מה השתנה מאזב-1960 הוא שונה.')
  expect(ours).toContain('מקורות: החוקים כפי שפורסמו19491995, מסמך 11995, מסמך 2')
  expect(ours.split('תקציר')).toHaveLength(2)
  expect(page({ explained: true, our_explanation: { ...our_explanation, what_is_left: true } })).toContain('מה נשאר ממנו')
  // We did check what changed since.
  expect(ours).not.toContain(OLDER_NOT_CHECKED)
  const valid = { status: 'valid' as const, ended_on: null, read_on: '2026-12-26' }
  expect(page({ explained: true, our_explanation, official_status: valid })).toContain('החוק הזה תקף. המאגר לא תמיד מעודכן. המקור')
  // The Knesset's own always comes first.
  const official = page({ our_explanation, official_summary: 'קובע דבר.' })
  expect(official).toContain('לפי התקציר הרשמי')
  expect(official).not.toContain(label)
})

it('says in the list that there is an explanation on the page, and only there', () => {
  const line = 'אין לחוק הזה תקציר במאגר של הכנסת. יש הסבר שלנו בדף החוק.'
  expect(text(list('', [law(4, 1, { explained: true }), law(3, 20)])).split('יש הסבר שלנו')).toHaveLength(2)
  expect(text(list('', [law(4, 1, { explained: true })]))).toContain(line)
  expect(text(list('', [law(4, 1, { explained: true })], { 4: { official: 'תקציר' } }))).not.toContain('הסבר שלנו')
})

it('says once above a list with older laws that nobody checked them, and not in the rows', () => {
  const html = text(list())
  expect(html.split(OLDER_IN_LIST)).toHaveLength(2)
  expect(html).not.toContain(OLDER_NOT_CHECKED)
  expect(html).toContain('4 חוקים')
  expect(html).toContain('החוקים שהתקבלו מאז הכנסת הראשונה, מהמאגר הרשמי של הכנסת.')
  expect(text(list('', laws.slice(0, 3)))).toContain('מאז תחילת הכנסת ה־20,')
  expect(text(list('?knesset=25'))).not.toContain(OLDER_IN_LIST)
  expect(text(list('?knesset=20'))).toContain(OLDER_IN_LIST)
  expect(text(list('', laws.slice(0, 2)))).not.toContain(OLDER_IN_LIST)
})

it('offers every Knesset, the newest first', () => {
  const options = [...list().matchAll(/<option[^>]*>([^<]*)/g)].map((m) => m[1])
  expect(options).toEqual(['כל הכנסות', 'הכנסת ה־26 (1)', 'הכנסת ה־25 (1)', 'הכנסת ה־20 (1)', 'הכנסת ה־1 (1)'])
})

it('waits for a summary only where one will come', () => {
  const html = text(list('?waiting=1'))
  expect(html).toContain('חוק אחד שממתינים לתקציר')
  expect(text(list())).toContain('אין לחוק הזה תקציר במאגר של הכנסת.')
  const home = text(render(<HomePage />, '/', null, [[['laws'], laws], [['axes'], []], [['summaries'], { 2: { official: 'תקציר' }, 3: { official: 'ישן' } }], [['example'], null]]))
  expect(home).toContain('עוד חוק אחד ממתין לתקציר')
  expect(home).not.toContain('חוק מספר 3')
})

it('says on the page of an older law what is missing, and offers no vote', () => {
  const bare = page({})
  expect(bare).toContain(OLDER_NOT_CHECKED)
  expect(bare).toContain('אין תקציר לחוק הזה')
  expect(bare).not.toMatch(/עוד לא פרסמה|ההצבעה הסופית/)
  expect(page({ official_summary: 'קובע דבר.' })).toContain('מה החוק שינה כשהתקבל, לפי התקציר הרשמי')
  const named = page({ maybe_repealed_by: { id: 9, title: 'חוק (ביטול)', published_at: null } })
  expect(named.indexOf('התקבל חוק בשם')).toBeGreaterThan(-1)
  expect(named.indexOf('התקבל חוק בשם')).toBeLessThan(named.indexOf(OLDER_NOT_CHECKED))
  expect(page({ term: 25 })).not.toContain(OLDER_NOT_CHECKED)
})

it('never counts an older law in the results, even with tags', () => {
  const tags = [{ axis: 'economy', direction: 1 }]
  const rows = [law(2, 25, { tags, analyzed_at: 'x' })].map((l) => ({ law: l, verdict: { kind: 'positive' as const, score: 1, contributions: [] } }))
  expect(countRows(rows).analysed).toBe(1)
  const views = { economy: { position: 2, importance: 1 } }
  const all = [law(2, 25, { tags, analyzed_at: 'x' }), law(3, 20, { tags, analyzed_at: 'x' })]
  const html = text(render(<HomePage />, '/', views, [[['laws'], all], [['axes'], []], [['summaries'], {}], [['example'], null]]))
  expect(html).toContain('שלא מצאנו שבוטלו או הסתיימו (1)')
})

it('takes the numbers on the method page from the data', () => {
  const method = (coverage: object) => text(render(<MethodPage />, '/how', null, [[['axes'], []], [['coverage'], coverage]]))
  expect(method({ laws: 7756, without_summary: 6386, summaries_since_term: 20 }))
    .toContain('ל־6,386 מתוך 7,756 החוקים באתר אין תקציר רשמי. לרוב החוקים יש תקציר רק החל מהכנסת ה־20.')
  expect(method({ laws: 5, without_summary: 0, summaries_since_term: 1 })).not.toContain('אין תקציר רשמי')
})

it("says what the Knesset's list says became of an older law, in place of our not knowing", () => {
  const said = (status: OfficialStatus['status'], ended_on: string | null = null, more: Partial<LawDetail> = {}) =>
    page({ official_status: { status, ended_on, read_on: '2026-12-26' }, ...more })
  const texts = {
    'לפי מאגר הכנסת, החוק הזה בוטל.': said('repealed'),
    'לפי מאגר הכנסת, החוק הזה פקע ב־31 בדצמ׳ 1999.': said('expired', '1999-12-31'),
    'לפי מאגר הכנסת, החוק הזה פקע.': said('expired'),
    'במאגר הכנסת החוק הזה מסומן „נושן”.': said('outdated'),
    'לפי מאגר הכנסת, החוק הזה תקף. המאגר לא תמיד מעודכן, ולא בדקנו אם החוק תוקן מאז.': said('valid'),
  }
  for (const [sentence, html] of Object.entries(texts)) {
    expect(html).toContain(`${sentence} המקור: המאגר הפתוח של הכנסת, נקרא ב־26 בדצמ׳ 2026.`)
    expect(html).not.toContain(OLDER_NOT_CHECKED)
  }
  expect(page({ official_status: null })).toContain(OLDER_NOT_CHECKED)
  // Never on a page of the covered Knessets, whatever the server says.
  expect(said('repealed', null, { term: 25 })).not.toContain('מאגר הכנסת, החוק הזה')
})
