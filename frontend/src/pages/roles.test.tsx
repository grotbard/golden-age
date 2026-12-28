import { Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { MAY_LEAVE, NOT_ACTIVITY } from '../components/Roles'
import type { Committee, Holder, Legislator, Ministry, Role } from '../lib/types'
import { render } from '../test/render'
import { CommitteePage, MinistryPage } from './HoldersPage'
import { LegislatorPage } from './LegislatorPage'
import { LegislatorsPage } from './LegislatorsPage'
import { MethodPage } from './MethodPage'

const role = (title: string, more: Partial<Role> = {}): Role => ({
  kind: 'minister', title, acting: false, term: 25, government: 37, committee: null, ministry: null, faction: null, older: false, start: '2023-01-01', end: null, maybe_earlier: false, at_the_latest: false, ...more,
})
const on = (name: string, more: Partial<Role> = {}) =>
  role('חברת ועדה', { kind: 'committee_member', government: null, committee: { id: 3, name, parent: null }, ...more })
const MEMBER: Legislator = {
  id: 1, first_name: 'דנה', last_name: 'לוי', factions: [{ id: 5, term: 25, name: 'סיעה א', party: 'סיעה א', start: '2022-11-15', end: null }],
  service: [{ start: '2022-11-15', end: null }], totals: { for: 0, against: 0, abstained: 0, present: 0, recorded: 0 }, votes: [], replaced: [],
  roles: [], checked_on: '2026-12-26', older_checked_on: null, covered: true, role: null, in_government: false, government_titles: [], committees: [], photo: null, small_photo: null, photo_year: null,
}
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
const page = (more: Partial<Legislator>, positions: { economy: { position: number; importance: number } } | null = null) =>
  render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, '/legislators/1', positions, [
    [['legislator', '1'], { ...MEMBER, ...more }], [['laws'], []], [['axes'], []]])

it('shows roles by government and by Knesset, the latest first, above the votes', () => {
  const html = page({ roles: [
    role('שרת החוץ', { government: 38, start: '2026-12-10', ministry: { id: 4, name: 'משרד החוץ' } }), role('שרת האוצר', { end: '2024-01-01' }),
    on('ועדת הכספים', { end: '2023-05-01' }), role('יו"ר ועדה', { kind: 'committee_chair', government: null, committee: { id: 9, name: 'ועדת מים', parent: 'ועדת הכלכלה' } }),
  ] })
  const order = ['הממשלה ה־38', 'הממשלה ה־37', 'הכנסת ה־25<', 'ההצבעות הסופיות'].map((t) => html.lastIndexOf(t))
  expect(order.every((at) => at > -1)).toBe(true)
  expect(order).toEqual([...order].sort((a, b) => a - b))
  expect(html).toContain('href="/ministries/4"')
  expect(text(html)).toContain('(ועדת משנה של ועדת הכלכלה)')
  expect(text(html)).toContain('חברות בוועדות (1)')
  expect(html).toContain(NOT_ACTIVITY)
  expect(html).toContain('נבדק ב־')
})

it('says apart that a minister is not in the Knesset now', () => {
  const left = page({ service: [{ start: '2022-11-15', end: '2026-12-15' }], roles: [role('שר החוץ', { government: 38 })] })
  expect(text(left)).toMatch(/שר החוץ .*כעת לא בין חברי הכנסת\. שרים וסגני שרים יכולים/)
  expect(page({ roles: [role('שר החוץ')] })).not.toContain('כעת לא בין')
  expect(page({ service: [{ start: '2022-11-15', end: '2023-01-01' }] })).not.toContain(MAY_LEAVE)
})

it('says that there are no roles only once they were read', () => {
  expect(page({})).toContain('לא רשומים במאגר תפקידים')
  expect(page({ checked_on: null })).not.toContain('תפקידים נוספים')
  expect(page({ checked_on: null })).toContain('התפקידים עוד לא נטענו.')
  expect(page({})).not.toContain('עוד לא נטענו')
})

it('is the same for every visitor', () => {
  const roles = [role('שר החוץ'), on('ועדת הכספים')]
  expect(page({ roles }, { economy: { position: 2, importance: 1 } })).toBe(page({ roles }))
})

it('filters the list by the government and by a committee, and shows a deputy minister', () => {
  const others = [
    { ...MEMBER, role: { kind: 'minister', title: 'שרת האוצר', at: 'משרד האוצר' }, in_government: true },
    { ...MEMBER, id: 2, first_name: 'רון', role: { kind: 'deputy_minister', title: 'סגן שר במשרד האוצר', at: 'משרד האוצר' } },
    { ...MEMBER, id: 3, first_name: 'גיל', role: { kind: 'committee_chair', title: 'יו"ר ועדה', at: 'ועדת הכספים' }, committees: [7] },
  ]
  const list = (query: string) => text(render(<LegislatorsPage />, `/legislators${query}`, null, [
    [['legislators'], others], [['committees'], [{ id: 7, name: 'ועדת הכספים' }]]]))
  expect(list('')).toContain('סגן שר במשרד האוצר')
  expect(list('')).toMatch(/יו(&quot;|")ר ועדה, ועדת הכספים/)
  expect(list('?government=members')).toMatch(/תוצאה אחת.*דנה לוי/)
  expect(list('?government=members')).not.toContain('רון')
  expect(list('?government=deputies')).toMatch(/תוצאה אחת.*רון לוי/)
  expect(list('')).toContain('סגני שרים אינם חברי הממשלה.')
  expect(list('?committee=7')).toMatch(/תוצאה אחת.*גיל לוי/)
})

const holder = (name: string, more: Partial<Holder> = {}): Holder => ({
  person_id: 1, name, is_member: true, kind: 'minister', title: 'שר האוצר', acting: false, government: 38, start: '2026-12-10', end: null, maybe_earlier: false, at_the_latest: false, ...more,
})
it('links a holder only to a page that exists', () => {
  const data: Ministry = { id: 4, field_moved_to: null, gaps: [], name: 'משרד האוצר', checked_on: null, holders: [
    holder('דנה לוי'), holder('תמר בר', { person_id: 2, is_member: false, end: '2026-12-20' })] }
  const html = render(<Routes><Route path="/ministries/:id" element={<MinistryPage />} /></Routes>, '/ministries/4', null, [[['ministry', '4'], data]])
  expect(html).toContain('href="/legislators/1"')
  expect(html).not.toContain('href="/legislators/2"')
  expect(text(html)).toMatch(/כעת .*דנה לוי.*בעבר .*תמר בר/)
  expect(html).toContain(MAY_LEAVE)
})

it('names the committee that a subcommittee belongs to', () => {
  const data: Committee = { id: 3, name: 'ועדת מים', term: 25, parent: { id: 1, name: 'ועדת הכלכלה' }, subcommittees: [], holders: [], checked_on: null }
  const html = render(<Routes><Route path="/committees/:id" element={<CommitteePage />} /></Routes>, '/committees/3', null, [[['committee', '3'], data]])
  expect(text(html)).toContain('הכנסת ה־25 · ועדת משנה של ועדת הכלכלה')
  expect(html).toContain('href="/committees/1"')
})

const listed = (query: string, member: Partial<Legislator>, missing: { id: number | null; name: string; titles: string[] }[] = []) =>
  text(render(<LegislatorsPage />, `/legislators${query}`, null, [
    [['legislators'], [{ ...MEMBER, ...member }]], [['committees'], []], [['ministers-without-page'], missing]]))
const MINISTER = { in_government: true, role: { kind: 'minister' as const, title: 'שרת התיירות', at: 'משרד התיירות' } }

it('shows every government title in the list, in the order given', () => {
  expect(listed('', { ...MINISTER, government_titles: ['שרת התיירות', 'השרה המקשרת בין הממשלה לבין הכנסת'] }))
    .toContain('שרת התיירות · השרה המקשרת בין הממשלה לבין הכנסת')
  expect(listed('', { ...MINISTER, government_titles: ['ראש הממשלה', 'השר לשירותי דת', 'שר הפנים'] })).toContain('ראש הממשלה · השר לשירותי דת · שר הפנים')
})

it('names the ministers outside the list, only under the government', () => {
  const line = 'בממשלה גם, ולא כיהנו בכנסת מאז הכנסת ה־25: '
  const ron = { id: null, name: 'רון לוי', titles: ['שר העלייה'] }
  const noa = { id: null, name: 'נועה אור', titles: ['שרת התרבות', 'שרת הספורט'] }
  const show = (query: string, missing: typeof ron[]) => listed(query, { ...MINISTER, government_titles: ['שרת התיירות'] }, missing)
  expect(show('?government=members', [ron])).toContain(`${line}רון לוי (שר העלייה).`)
  expect(show('?government=members', [noa, ron])).toContain(`${line}נועה אור (שרת התרבות · שרת הספורט), רון לוי (שר העלייה).`)
  expect(show('?government=members', [ron])).toContain('בממשלה 1')
  // With a link for someone who was a member before.
  const link = (id: number | null) => render(<LegislatorsPage />, '/legislators?government=members', null, [
    [['legislators'], [{ ...MEMBER, ...MINISTER }]], [['ministers-without-page'], [{ ...ron, id }]]])
  expect(link(9)).toContain('href="/legislators/9"')
  expect(link(null)).not.toContain('href="/legislators/null"')
  for (const html of [show('?government=members', []), show('', [ron]), show('?government=deputies', [ron])]) expect(html).not.toContain('בממשלה גם')
})

it('does not give the first day we have as the start of a role that may be older', () => {
  const early = { start: '2022-11-15', end: '2022-12-29', maybe_earlier: true }
  const says = 'מתחילת הכנסת ה־25 או לפני כן, עד 29 בדצמ׳ 2022'
  const profile = text(page({ service: [], roles: [role('ראש הממשלה', early)] }))
  const ministry = text(render(<Routes><Route path="/ministries/:id" element={<MinistryPage />} /></Routes>, '/ministries/4', null, [
    [['ministry', '4'], { id: 4, field_moved_to: null, gaps: [], name: 'משרד', checked_on: null, holders: [holder('דנה לוי', early)] }]]))
  for (const html of [profile, ministry]) {
    expect(html).toContain(says)
    expect(html).not.toContain('15 בנוב׳ 2022 עד')
  }
  expect(text(page({ service: [], roles: [role('שר האוצר', { start: '2022-12-29', end: '2023-01-05' })] }))).toContain('29 בדצמ׳ 2022 עד 5 בינו׳ 2023')
})

it('never gives the first day of the 25th Knesset as the start of service', () => {
  const levin = { first_name: 'יריב', last_name: 'לוין', service: [{ start: '2022-11-15', end: null }], factions: [{ id: 5, term: 25, name: 'הליכוד', party: 'הליכוד', start: '2022-11-15', end: '2026-11-10' }] }
  const lapid = { first_name: 'יאיר', last_name: 'לפיד', service: [{ start: '2022-11-15', end: '2026-12-15' }], factions: [] }
  const joined = { service: [{ start: '2023-02-01', end: null }], factions: [] }
  const [a, b, c] = [levin, lapid, joined].map((m) => text(page(m)))
  expect(a).toContain('כהונה בכנסת מאז הכנסת ה־25 מתחילת הכנסת ה־25 כהונה בכנסות קודמות עוד לא מוצגת כאן.')
  expect(a).toContain('הכנסת ה־25: 15 בנוב׳ 2022 עד 10 בנוב׳ 2026')
  expect(b).toContain('מתחילת הכנסת ה־25 עד 15 בדצמ׳ 2026')
  expect(b).not.toContain('15 בנוב׳ 2022')
  expect(c).toContain('מ־1 בפבר׳ 2023 כהונה בכנסות קודמות')
})

it('says when a ministry has no minister, and where its field went', () => {
  const show = (holders: Holder[], moved: Ministry['field_moved_to'] = null) =>
    render(<Routes><Route path="/ministries/:id" element={<MinistryPage />} /></Routes>, '/ministries/4', null, [
      [['ministry', '4'], { id: 4, name: 'משרד העבודה', field_moved_to: moved, gaps: [], checked_on: null, holders }]])
  const none = 'לא רשום כעת שר במשרד הזה. ייתכן שהמשרד נסגר, או שתחומיו עברו למשרד אחר.'
  const past = holder('דנה לוי', { end: '2026-12-10' })
  expect(show([past])).toContain(none)
  expect(show([past, holder('רון בר', { kind: 'deputy_minister' })])).toContain(none)
  expect(show([past], { id: 8, name: 'משרד העבודה והרווחה' })).toContain('href="/ministries/8"')
  for (const now of [holder('רון בר'), holder('רון בר', { acting: true })]) expect(show([past, now])).not.toContain('לא רשום כעת')
})

it('explains the arrangements committee', () => {
  const show = (name: string) => render(<Routes><Route path="/committees/:id" element={<CommitteePage />} /></Routes>, '/committees/3', null, [
    [['committee', '3'], { id: 3, name, term: 26, parent: null, subcommittees: [], holders: [], checked_on: null }]])
  expect(show('הוועדה המסדרת')).toContain('סמכויות ועדת הכנסת היו בידיה רק עד שוועדת הכנסת נבחרה.')
  expect(show('ועדת הכספים')).not.toContain('סמכויות')
})

it('closes the roles from before the 25th Knesset, and links only to pages that exist', () => {
  const before = { older: true, end: '2015-01-01', start: '2013-03-18' }
  const roles = [
    role('שר החוץ', { government: 36, start: '2022-07-01', end: '2022-12-29', ministry: { id: 4, name: 'משרד החוץ' } }),
    role('שרת התחבורה', { ...before, government: 33, ministry: { id: null, name: 'משרד התחבורה' } }),
    role('שרת החינוך', { ...before, government: 33, ministry: { id: 9, name: 'משרד החינוך' } }),
    on('ועדת הכספים', { ...before, term: 19, committee: { id: null, name: 'ועדת המים', parent: 'ועדת הכלכלה' } }),
  ]
  const html = page({ roles, older_checked_on: '2026-12-20' })
  const at = html.indexOf('תפקידים לפני הכנסת ה־25 (3)')
  expect(at).toBeGreaterThan(html.indexOf('1 ביולי 2022'))
  for (const name of ['משרד התחבורה', 'ועדת המים', 'הכנסת ה־19', 'הממשלה ה־33']) expect(html.indexOf(name)).toBeGreaterThan(at)
  expect(html).toContain('href="/ministries/9"')
  expect(html).not.toMatch(/(committees|ministries)\/null/)
  expect(text(html)).toContain('נבדק ב־20 בדצמ׳ 2026.')
  expect(text(page({ roles: roles.slice(1) }))).toContain('נוספים על החברות בכנסת מאז תחילת הכנסת ה־25')
  expect(page({ roles: roles.slice(0, 1) })).not.toContain('לפני הכנסת ה־25 (')
  const note = 'תפקידים שנמשכו אל תוך הכנסת ה־25 או התחילו אחריה.'
  expect(text(html)).toContain(note)
  expect(text(page({ roles: roles.slice(1) }))).not.toContain(note)
})

it('shows all the service once the earlier Knessets were read, and says since when votes count', () => {
  const service = [{ start: '2009-02-24', end: null }]
  const read = text(page({ first_name: 'יריב', last_name: 'לוין', service, older_checked_on: '2026-12-26',
    votes: [{ law_id: 7, title: 'חוק', date: '2024-03-13', result: null }] }))
  expect(read).toContain('כהונה בכנסת מ־24 בפבר׳ 2009')
  expect(read).not.toContain('עוד לא מוצגת כאן')
  expect(read).toContain('שנערכו בזמן הכהונה, מאז הכנסת ה־25.')
  expect(read).toContain('נספרות רק הצבעות בקריאה שלישית מהכנסת ה־25 ואילך')
  // Someone who really began that day.
  expect(text(page({ service: [{ start: '2022-11-15', end: null }], older_checked_on: '2026-12-26' }))).toContain('כהונה בכנסת מ־15 בנוב׳ 2022')
})

it('names the gaps between ministers', () => {
  const data: Ministry = { id: 4, name: 'משרד הפנים', field_moved_to: null, checked_on: null, holders: [holder('דנה לוי')], gaps: [{ start: '2025-07-20', end: '2025-07-29', at_the_latest: false }, { start: '2025-10-22', end: '2026-11-11', at_the_latest: true }] }
  const html = render(<Routes><Route path="/ministries/:id" element={<MinistryPage />} /></Routes>, '/ministries/4', null, [[['ministry', '4'], data]])
  expect(text(html)).toMatch(/בין 20 ביולי 2025 ל־29 ביולי 2025 לא רשום במאגר שר במשרד\. ?בין 22 באוק׳ 2025 ל־11 בנוב׳ 2026 לא ידוע לנו על שר או ממלא מקום במשרד\./)
})

it('says when only the latest possible end of a role is known', () => {
  const end = { start: '2025-07-29', end: '2025-10-20', at_the_latest: true }
  const said = '29 ביולי 2025 עד 20 באוק׳ 2025 לכל המאוחר'
  expect(text(page({ roles: [role('ממלא מקום שר הבריאות', { ...end, acting: true })] }))).toContain(said)
  const data: Ministry = { id: 4, name: 'משרד הבריאות', field_moved_to: null, checked_on: null, gaps: [], holders: [holder('דנה לוי', end), holder('רון בר', { end: '2025-01-01' })] }
  const html = text(render(<Routes><Route path="/ministries/:id" element={<MinistryPage />} /></Routes>, '/ministries/4', null, [[['ministry', '4'], data]]))
  expect(html).toContain(said)
  expect(html.match(/לכל המאוחר/g)).toHaveLength(1)
})

const RABIN: Partial<Legislator> = {
  first_name: 'יצחק', last_name: 'רבין', covered: false, checked_on: '2026-12-26', older_checked_on: '2026-12-26',
  service: [{ start: '1974-01-21', end: '1995-11-04' }],
  factions: [{ id: 1, term: 8, name: 'המערך', party: 'המערך', start: '1974-01-21', end: '1977-06-13' }],
  roles: [role('ראש הממשלה', { term: 13, government: 25, older: true, start: '1992-07-13', end: '1995-11-04' })],
}
it('shows a member of the past with their roles open, and says why there are no votes', () => {
  const html = page(RABIN)
  expect(text(html)).toContain('באתר יש הצבעות רק מהכנסת ה־25 ואילך, ולכן אין כאן הצבעות של יצחק רבין.')
  expect(text(html)).toMatch(/הממשלה ה־25 ראש הממשלה/)
  // Nothing of what is only true of the members of now.
  for (const not of ['תפקידים לפני הכנסת', 'לא רשומים במאגר', 'מאז תחילת הכנסת', 'כעת לא בין', MAY_LEAVE, 'רישום ב־']) expect(html).not.toContain(not)
  expect(html).toContain('href="/method#corrections"')
  expect(page({ ...RABIN, roles: [] })).toContain('לא רשומים במאגר תפקידים נוספים על החברות בכנסת.')
})

it('names the provisional government, which had no number', () => {
  const html = page({ ...RABIN, roles: [role('שר האוצר', { term: 0, government: 0, older: true, start: '1948-05-14', end: '1949-03-10' })] })
  expect(html).toContain('הממשלה הזמנית')
  for (const not of ['הממשלה ה־0', 'הכנסת ה־0']) expect(html).not.toContain(not)
})

it('lists what we corrected beside what the data says', () => {
  const html = text(render(<MethodPage />, '/method#corrections', null, [[['corrected-roles'], { titles: [{ wrong: 'סגו שר', right: 'סגן שר', source: 'כתיב' }], ministries: [], roles: [
    { name: 'דנה לוי', title: 'שרת האוצר', start: '2025-07-20', end: '2026-01-01', ministry: 'משרד ישן', government: 21, shown: { title: 'שרת האוצר', start: '2025-07-20', end: '2025-10-20', at_the_latest: true, ministry: '', government: 34 }, source: 'החלטה 3290.', source_url: 'https://www.gov.il/he/pages/dec3290-2025' },
    { name: 'רון בר', title: 'שר', start: '1950-01-01', end: null, ministry: null, government: null, shown: null, source: 'ערך.', source_url: 'https://he.wikipedia.org/wiki/x' }] }]]))
  expect(html).toContain('מה תיקנו (3)')
  expect(html).toMatch(/דנה לוי במאגר: .* 1 בינו׳ 2026 · המשרד: משרד ישן · הממשלה ה־21 באתר: .* 20 באוק׳ 2025 לכל המאוחר · בלי שם משרד · הממשלה ה־34 .*מקור: החלטה 3290\. לעמוד באתר הממשלה/)
  expect(html).toContain('במאגר: „סגו שר”. באתר: „סגן שר”.')
  expect(html).toMatch(/רון בר במאגר: .*עד היום באתר: לא מוצג מקור: ערך\. לערך בוויקיפדיה/)
})
