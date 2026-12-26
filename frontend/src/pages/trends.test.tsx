import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'
import { listAddress, measures, toPanels } from '../lib/trends'
import type { Law, MonthBar, PaceData, Trends } from '../lib/types'
import { render } from '../test/render'
import { TrendListPage } from './TrendListPage'
import { TrendsPage } from './TrendsPage'

const bar = (key: string, laws: number[], more: Partial<MonthBar> = {}): MonthBar =>
  ({ key, label: `חודש ${key}`, list_title: `החוקים של ${key}`, laws, count: laws.length, term: 25, partial: false, recess: null, ...more })
const chart: PaceData = {
  key: 'pace', title: 'כותרת', definition: 'הגדרה.', source: 'המאגר', period: { start: '2023-07-01', end: '2024-08-10' },
  bars: [
    bar('2023-07', [1, 2, 3], { recess: 'part' }), bar('2023-08', [], { recess: 'whole' }), bar('2023-09', [4]),
    ...['2023-10', '2023-11', '2023-12', '2024-01', '2024-02', '2024-03', '2024-04', '2024-05', '2024-06', '2024-07'].map((k) => bar(k, [])),
    bar('2024-08', [5], { partial: true }),
  ],
  recesses: [{ start: '2023-07-17', end: '2023-08-31' }],
  left_out: { key: 'no-vote', label: 'אין הצבעה', list_title: 'חוקים בלי הצבעה', laws: [6, 7], count: 2 },
}
const data: Trends = { as_of: '2024-08-10', voted_on: { 1: '2023-07-03', 2: '2023-07-04', 3: '2023-07-05', 4: '2023-09-01', 5: '2024-08-01' }, charts: [chart] }
const laws: Law[] = [1, 2, 3, 4, 5, 6, 7, 8].map((id) => ({
  id, title: `חוק ${id}`, term: 25, committee: null, published_at: '2024-01-01T00:00:00Z', analyzed_at: null, tags: [], repeal: null, repeals: [], validity: null,
}))
const show = (address: string, trends = data) =>
  render(
    <Routes><Route path="/trends" element={<TrendsPage />} /><Route path="/trends/:chart/:measure" element={<TrendListPage />} /></Routes>,
    address, null, [[['trends'], trends], [['laws'], laws], [['axes'], []], [['summaries'], {}]],
  )
const text = (html: string) => html.replace(/<[^>]+>/g, ' ')

it('opens, for every number, a list with exactly those laws', () => {
  const page = show('/trends')
  for (const measure of measures(chart)) {
    const address = listAddress(chart, measure)
    expect(page.includes(`href="${address}"`)).toBe(measure.count > 0)
    const list = show(address)
    expect([...list.matchAll(/href="\/laws\/(\d+)"/g)].map((m) => Number(m[1]))).toEqual(measure.laws)
    if (measure.count) expect(list).toMatch(new RegExp(`role="status"[^>]*>(${measure.count} חוקים|חוק אחד)<`))
    expect(list).not.toContain('הנתונים השתנו')
  }
})

it('gives every month its number in the chart and in the table', () => {
  const page = show('/trends')
  expect(page).toContain('aria-label="חודש 2023-07: 3 חוקים (חלקו בפגרה)"')
  expect(page).toContain('חודש 2023-08: אין חוקים (כולו בפגרה)')
  expect(page).toContain('aria-label="חודש 2024-08: חוק אחד (החודש עוד לא הסתיים)"')
  expect(page.match(/<tr/g)).toHaveLength(chart.bars.length + 1)
})

it('states the period, the source, the day of the data, and what is not in it', () => {
  const page = text(show('/trends'))
  for (const said of ['הגדרה.', 'מקור: המאגר', 'הנתונים נכונים ל־', 'פגרת האביב לא מופיעה במאגר', 'נתון חלקי', 'הכנסת ה־25']) expect(page).toContain(said)
})

it('says when an old link no longer matches the data', () => {
  expect(text(show('/trends/pace/2023-07?n=2'))).toContain('הנתונים השתנו מאז שהקישור הזה נוצר')
  expect(text(show('/trends/pace/2023-07'))).not.toContain('הנתונים השתנו')
  for (const gone of ['/trends/pace/1999-01?n=4', '/trends/other/2023-07']) expect(text(show(gone))).toContain('הרשימה הזאת כבר לא קיימת')
})

it('shows the day of the vote next to the day of publication', () => {
  expect(text(show('/trends/pace/2023-09'))).toMatch(/ההצבעה הסופית: .*2023 · פורסם: .*2024/)
})

it('puts a recess where its days are', () => {
  const [first, second] = toPanels(chart)
  expect([first.bars.length, second.bars.length]).toEqual([12, 2])
  // 17 July: 16 of 31 days have passed. It ends with August.
  expect(first.recesses).toEqual([{ from: 16 / 31 / 12, to: 2 / 12 }])
  expect(second.recesses).toEqual([])
})

it('says so before the data was imported', () => {
  expect(text(show('/trends', { as_of: null, voted_on: {}, charts: [] }))).toContain('הנתונים עוד לא נטענו')
})
