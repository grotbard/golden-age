import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { listAddress, measures, toPanels } from '../lib/trends'
import type { Bar, Chart, Law, Trends } from '../lib/types'
import { render } from '../test/render'
import { TrendListPage } from './TrendListPage'
import { TrendsPage } from './TrendsPage'

const bar = (key: string, laws: number[] | null, more: Partial<Bar> = {}): Bar => ({
  key, label: `חודש ${key}`, list_title: `החוקים של ${key}`, list_about: null, laws, count: laws?.length ?? 0, source_url: null, highlight: false, remark: null, month: null, ...more,
})
const month = (key: string, laws: number[], more: Partial<NonNullable<Bar['month']>> = {}, highlight = false) =>
  bar(key, laws, { highlight, month: { term: 25, partial: false, recess: null, ...more } })
const pace: Chart = {
  key: 'pace', title: 'כותרת', definition: ['הגדרה.'], period: 'התקופה.', by_ai: 'זוהו בבינה מלאכותית.',
  bars: [
    month('2023-07', [1, 2, 3], { recess: 'part' }, true), month('2023-08', [], { recess: 'whole' }), month('2023-09', [4]),
    ...['2023-10', '2023-11', '2023-12', '2024-01', '2024-02', '2024-03', '2024-04', '2024-05', '2024-06', '2024-07'].map((k) => month(k, [])),
    month('2024-08', [5], { partial: true }),
  ],
  recesses: [{ start: '2023-07-17', end: '2023-08-31' }],
  notes: [['לא נספרו ', { list: 'no-vote', text: '2 חוקים' }, ' בלי הצבעה.']],
  lists: [bar('no-vote', [6, 7])],
}
const bills: Chart = {
  key: 'private', title: 'הצעות פרטיות', definition: ['הצעות.'], period: '', by_ai: null, recesses: [], notes: [['מיזוג.']], lists: [],
  bars: [bar('submitted', null, { count: 6839, source_url: 'https://feed/query' }), bar('passed', [1, 2], { remark: '2.9%' })],
}
const fact: Chart = { key: 'war', title: 'בלי תרשים', definition: ['בשם של ', { list: 'named', text: 'חוק אחד' }, '.'], period: '', by_ai: null, bars: [], recesses: [], notes: [], lists: [bar('named', [8])] }
const data: Trends = { as_of: '2024-08-10', voted_on: { 1: '2023-07-03', 2: '2023-07-04', 3: '2023-07-05', 4: '2023-09-01', 5: '2024-08-01' }, charts: [pace, bills, fact] }
const laws: Law[] = [1, 2, 3, 4, 5, 6, 7, 8].map((id) => ({
  id, title: `חוק ${id}`, term: 25, committee: null, published_at: '2024-01-01T00:00:00Z', analyzed_at: null, tags: [], repeal: null, repeals: [], domains: [], validity: null,
}))
const show = (address: string, trends = data) =>
  render(
    <Routes><Route path="/trends" element={<TrendsPage />} /><Route path="/trends/:chart/:measure" element={<TrendListPage />} /></Routes>,
    address, null, [[['trends'], trends], [['laws'], laws], [['axes'], []], [['summaries'], {}]],
  )
const text = (html: string) => html.replace(/<[^>]+>/g, ' ')

it('opens, for every number, a list with exactly those laws', () => {
  const page = show('/trends')
  for (const chart of data.charts) {
    for (const measure of measures(chart)) {
      const address = listAddress(chart, measure)
      expect(address === null).toBe(!measure.laws?.length)
      if (!address) continue
      expect(page).toContain(`href="${address}"`)
      const list = show(address)
      expect([...list.matchAll(/href="\/laws\/(\d+)"/g)].map((m) => Number(m[1]))).toEqual(measure.laws)
      expect(list).toMatch(new RegExp(`role="status"[^>]*>(${measure.count} חוקים|חוק אחד)<`))
      expect(list).not.toContain('הנתונים השתנו')
    }
  }
})

it('says first below a chart that AI made its groups, with a link to how', () => {
  const page = show('/trends')
  const said = page.indexOf('זוהו בבינה מלאכותית. <a class="underline underline-offset-4" href="/method">')
  expect(said).toBeGreaterThan(0)
  expect(said).toBeLessThan(page.indexOf('לא נספרו '))
  expect(page.match(/href="\/method"/g)).toHaveLength(1)
})

it('explains a list at its top when its title is not enough', () => {
  const lists = [bar('no-vote', [6, 7], { list_about: 'הסבר על הרשימה.' })]
  const page = show('/trends/pace/no-vote', { ...data, charts: [{ ...pace, lists }] })
  expect(page.indexOf('הסבר על הרשימה.')).toBeGreaterThan(page.indexOf('<h1'))
  expect(page.indexOf('הסבר על הרשימה.')).toBeLessThan(page.indexOf('href="/laws/6"'))
})

it('gives every number in the chart and in its table', () => {
  const page = show('/trends')
  expect(page).toContain('aria-label="חודש 2023-07: 3 חוקים (חלקו בפגרה)"')
  expect(page).toContain('חודש 2023-08: אין חוקים (כולו בפגרה)')
  expect(page).toContain('aria-label="חודש 2024-08: חוק אחד (החודש עוד לא הסתיים)"')
  expect(page.match(/<table/g)).toHaveLength(2)
  expect(page.match(/<tr/g)).toHaveLength(pace.bars.length + bills.bars.length + 2)
})

it('gives bills that never became laws their source instead of a list', () => {
  const page = show('/trends')
  expect(text(page).match(/6,839/g)).toHaveLength(2)
  expect(page).toContain('href="https://feed/query"')
  expect(page).not.toContain('/trends/private/submitted')
  expect(text(show('/trends/private/submitted'))).toContain('הרשימה הזאת כבר לא קיימת')
})

it('marks only the bar the headline talks about', () => {
  expect(show('/trends').match(/bg-gold/g)).toHaveLength(1)
})

it('states the period, the source and the day of the data', () => {
  const page = text(show('/trends'))
  for (const said of ['הגדרה.', 'התקופה.', 'מקור: המאגר הפתוח של הכנסת', 'הנתונים נכונים ל־', 'אותו קנה מידה בכל השנים', 'הכנסת ה־25']) expect(page).toContain(said)
})

it('says when an old link no longer matches the data', () => {
  expect(text(show('/trends/pace/2023-07?n=2'))).toContain('הנתונים השתנו מאז שהקישור הזה נוצר')
  expect(text(show('/trends/pace/2023-07'))).not.toContain('הנתונים השתנו')
  for (const gone of ['/trends/pace/1999-01?n=4', '/trends/other/2023-07']) expect(text(show(gone))).toContain('הרשימה הזאת כבר לא קיימת')
})

it('shows the day of the vote next to the day of publication', () => {
  expect(text(show('/trends/pace/2023-09'))).toMatch(/ההצבעה הסופית: .*2023 · פורסם: .*2024/)
})

it('puts a recess where its days are, and starts each Knesset anew', () => {
  const next = month('2024-09', [], { term: 26 })
  const [first, second] = toPanels({ ...pace, bars: [...pace.bars, next] })
  expect(first.panels.map((p) => p.bars.length)).toEqual([12, 2])
  // 17 July: 16 of 31 days have passed. It ends with August.
  expect(first.panels.map((p) => p.recesses)).toEqual([[{ from: 16 / 31 / 12, to: 2 / 12 }], []])
  expect(second).toEqual({ term: 26, panels: [{ bars: [next], recesses: [] }] })
})

it('says so before the data was imported', () => {
  expect(text(show('/trends', { as_of: null, voted_on: {}, charts: [] }))).toContain('הנתונים עוד לא נטענו')
})

it('links to the method from every AI notice, since small screens have no menu item for it', () => {
  const repeal: Law['repeal'] = { effective_on: '2024-01-01', basis: 'ai', source_url: 'https://x', repealing: { id: 9, title: 'חוק מבטל', published_at: null } }
  const list = show('/trends/pace/2023-09')
  expect(list).not.toContain('href="/method"')
  const page = render(
    <Routes><Route path="/trends/:chart/:measure" element={<TrendListPage />} /></Routes>, '/trends/pace/2023-09', null,
    [[['trends'], data], [['laws'], laws.map((law) => ({ ...law, repeal }))], [['axes'], []], [['summaries'], {}]],
  )
  expect(page).toContain('href="/method"')
})
