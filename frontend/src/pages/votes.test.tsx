import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { VoteSection } from '../components/VoteSection'
import type { AnyMember, FinalVote, LawVote, Legislator } from '../lib/types'
import { WHY_NOT_RECORDED } from '../lib/votes'
import { render } from '../test/render'
import { LegislatorPage } from './LegislatorPage'
import { LegislatorsPage } from './LegislatorsPage'

const VOTE: FinalVote = {
  date: '2024-03-13', method: 'electronic', totals: { for: 1, against: 1, abstained: 0, present: 0, recorded: 2 },
  factions: [
    { id: 5, name: 'סיעה א', members: [
      { id: 1, name: 'דנה לוי', result: 'for', left_faction: null }, { id: 2, name: 'רון כהן', result: null, left_faction: null }] },
    { id: 6, name: 'סיעה ב', members: [{ id: 3, name: 'נועה בר', result: 'against', left_faction: 'סיעה א' }] },
  ],
  replaced: [{ id: 4, name: 'גיל שמש' }],
}
const section = (data: LawVote) => render(<VoteSection lawId={7} />, '/laws/7', null, [[['law-vote', 7], data]])

it('shows the counts out of 120, and why a member may not be recorded', () => {
  const html = section({ checked_at: 'x', vote: VOTE })
  expect(html).toContain('בהצבעה נרשמו 2 מתוך 120 חברי הכנסת.')
  expect(html).toContain(WHY_NOT_RECORDED)
  expect(html).toContain('ללא רישום בהצבעה: 1')
  expect(html).toContain('הסיעה הרשומה השתנתה באותו יום; קודם: סיעה א')
  expect(html).toMatch(/חילופים באותו יום:.*גיל שמש/)
})

it('tells apart a vote not found, one without names, and one never looked for', () => {
  const none = section({ checked_at: 'x', vote: null })
  const hands = section({ checked_at: 'x', vote: { ...VOTE, method: 'show_of_hands', totals: null, factions: [], replaced: [] } })
  const never = section({ checked_at: null, vote: null })
  expect(none).toContain('לא נמצאה הצבעה סופית רשומה.')
  expect(hands).toContain('בהרמת ידיים, ולא נרשמה לפי שמות')
  expect(hands).not.toContain('מתוך 120')
  expect(never).toContain('עוד לא חיפשנו')
  expect(never).not.toContain('לא נמצאה')
})

const faction = (id: number, term: number, name: string) => ({ id, term, name, party: name, start: '2022-11-15', end: null })
const MEMBER: Legislator = {
  id: 1, first_name: 'דנה', last_name: 'לוי', factions: [faction(5, 25, 'סיעה א'), faction(9, 26, 'סיעה א')],
  service: [{ start: '2022-11-15', end: null }], totals: { for: 1, against: 0, abstained: 0, present: 0, recorded: 1 },
  votes: [{ law_id: 7, title: 'חוק שבע', date: '2024-03-13', result: 'for' }, { law_id: 8, title: 'חוק שמונה', date: '2024-03-12', result: null }],
  replaced: [], roles: [], checked_on: null, older_checked_on: null, covered: true, role: null, in_government: false, government_titles: [], committees: [], photo: null, small_photo: null, photo_year: null,
}
const VIEWS = { economy: { position: 2, importance: 1 } }
const page = (query = '', positions: typeof VIEWS | null = null) =>
  render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, `/legislators/1${query}`, positions, [
    [['legislator', '1'], MEMBER],
    [['laws'], [{ id: 7, title: 'חוק שבע', term: 25, committee: null, published_at: null, analyzed_at: 'x', tags: [{ axis: 'economy', direction: 1 }], repeal: null, repeals: [], validity: null }]],
    [['axes'], [{ key: 'economy', name: 'כלכלה', negative_pole: '', positive_pole: '', statement: '', statement_sign: 1 }]],
  ])

it('lists every vote held while the member served, with its filters', () => {
  const all = page()
  expect(all).toContain('רישום ב־1 מתוך 2 הצבעות סופיות')
  expect(all.indexOf('חוק שבע')).toBeLessThan(all.indexOf('חוק שמונה'))
  for (const query of ['?vote=for', '?topic=economy']) expect(page(query)).not.toContain('חוק שמונה')
  expect(page('?vote=none')).not.toContain('חוק שבע')
})

it('never compares a member with the visitor', () => {
  expect(page('', VIEWS)).toBe(page('', null))
})

it('lists the last Knesset first, under one label of the party', () => {
  expect(page()).toMatch(/סיעות, מהאחרונה לראשונה.*סיעה א.*הכנסת ה־26.*הכנסת ה־25/)
  expect(page().split('סיעה א')).toHaveLength(2)
})

it('finds members by name and by any faction they had', () => {
  const others = [MEMBER, { ...MEMBER, id: 2, first_name: 'רון', last_name: 'כהן', factions: [faction(6, 25, 'סיעה ב')] }]
  const list = (query: string) => render(<LegislatorsPage />, `/legislators${query}`, null, [[['legislators'], others], [['members'], ALL]])
  expect(list('')).toContain('2 תוצאות')
  expect(list('').match(/<option[^>]*>סיעה /g)).toHaveLength(2) // Each name once.
  expect(list(`?faction=${encodeURIComponent('סיעה ב')}`)).not.toContain('דנה לוי')
  expect(list(`?q=${encodeURIComponent('דנה')}`)).toContain('תוצאה אחת')
})

const ALL: AnyMember[] = [
  { id: 1, first_name: 'דנה', last_name: 'לוי', knessets: [{ term: 26, factions: ['סיעה א'] }, { term: 25, factions: ['סיעה א'] }], small_photo: null, photo_year: null },
  { id: 2, first_name: 'רון', last_name: 'כהן', knessets: [{ term: 25, factions: ['סיעה ב'] }], small_photo: null, photo_year: null },
  { id: 8, first_name: 'יצחק', last_name: 'ישן', knessets: [{ term: 11, factions: ['המערך'] }, { term: 10, factions: ['המערך'] }, { term: 8, factions: ['המערך', 'העבודה'] }], small_photo: null, photo_year: null },
  { id: 9, first_name: 'יצחק', last_name: 'ישן', knessets: [{ term: 1, factions: ['מפא"י'] }], small_photo: null, photo_year: null },
]
const search = (query: string, all: AnyMember[] | null = ALL) =>
  render(<LegislatorsPage />, `/legislators${query}`, null, [[['legislators'], [MEMBER]], ...(all ? [[['members'], all] as [unknown[], unknown]] : [])])
const OLD = encodeURIComponent('יצחק ישן')

it('searches everyone since the first Knesset, and tells apart two people of one name', () => {
  const html = search(`?q=${OLD}`)
  expect(html).toContain('2 תוצאות')
  expect(html).toMatch(/legislators\/8".*הכנסות 8, 10, 11<.*legislators\/9".*הכנסת ה־1</)
  expect(search('')).not.toContain('legislators/8')
  // Whatever Knesset is chosen.
  expect(search(`?q=${OLD}&knesset=8`)).toMatch(/legislators\/8".*בכנסות אחרות.*legislators\/9"/)
  expect(search(`?q=${encodeURIComponent('דנה')}&knesset=1`)).toMatch(/בכנסות אחרות.*legislators\/1"/)
})

it('says that the search covers every Knesset, but not beside a filter that makes it cover less', () => {
  const says = 'החיפוש לפי שם הוא בכל הכנסות.'
  for (const query of ['', '?knesset=8', `?q=${OLD}`]) expect(search(query)).toContain(says)
  for (const query of ['?committee=7', '?government=members', `?knesset=8&faction=${encodeURIComponent('המערך')}`]) expect(search(query)).not.toContain(says)
})

it('never says that there are no results before everyone was looked at', () => {
  for (const query of [`?q=${OLD}`, '?knesset=8']) {
    expect(search(query, null)).not.toContain('תוצאות')
    expect(search(query, null)).not.toContain('ניקוי הסינון')
  }
  expect(search(`?q=${OLD}`, null)).toContain('מחפשים גם בכנסות הקודמות…')
  expect(search('', null)).toContain('תוצאה אחת')
  expect(search(`?q=${encodeURIComponent('אף אחד')}`)).toContain('0 תוצאות')
})

it('lists one Knesset with the factions of that time', () => {
  const html = search('?knesset=8')
  expect(html).toContain('תוצאה אחת')
  expect(html.match(/<option[^>]*>[^<]*/g)!.map((o) => o.replace(/.*>/, '')).slice(-2)).toEqual(['המערך', 'העבודה'])
  expect(html).not.toContain('member-government')
  expect(search(`?knesset=8&faction=${encodeURIComponent('העבודה')}`)).toContain('legislators/8')
  expect(search('?knesset=all')).toContain('4 תוצאות')
})

it('folds the factions from before for whoever also has newer ones', () => {
  const html = render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, '/legislators/1', null, [
    [['legislator', '1'], { ...MEMBER, factions: [faction(2, 23, 'סיעה א'), faction(3, 24, 'סיעה ישנה'), faction(4, 24, 'סיעה א'), ...MEMBER.factions] }], [['laws'], []], [['axes'], []]])
  expect(html).toMatch(/סיעה א<.*<details[^>]*><summary[^>]*>לפני הכנסת ה־25<\/summary>.*24: <span[^>]*>סיעה א<.*24: <span[^>]*>סיעה ישנה<.*23: <span[^>]*>סיעה א<.*שם חדש אינו בהכרח/) // In the order of time, never grouped.
})
