import { Route, Routes } from 'react-router'
import { expect, it, vi } from 'vitest'
import type { AnyMember, Credit, FactionPeriod, Legislator, Party } from '../lib/types'
import { partiesOf } from '../lib/votes'
import { render } from '../test/render'
import { LegislatorPage } from './LegislatorPage'
import { LegislatorsPage } from './LegislatorsPage'

const site = vi.hoisted(() => ({ contact: null as string | null }))
vi.mock('../lib/session', async (original) => {
  const real = await original<typeof import('../lib/session')>()
  return { ...real, useSession: () => ({ ...real.useSession(), config: site.contact ? { contact: site.contact } : null }) }
})

const CREDIT: Credit = {
  address: '/api/pictures/aa.webp', author: 'צלם לדוגמה', year: '2016', licence: 'CC BY-SA 4.0',
  licence_url: 'https://creativecommons.org/licenses/by-sa/4.0/', source: 'https://commons.wikimedia.org/?curid=5',
}
const faction = (name: string, party: string, start: string, term = 25): FactionPeriod => ({ id: 1, term, name, party, start, end: null })
const MEMBER: Legislator = {
  id: 1, first_name: 'דנה', last_name: 'לוי', factions: [faction('אלף', 'אלף', '2022-11-15'), faction('בית בראשות גימל', 'בית', '2024-01-01'), faction('בית', 'בית', '2026-11-10', 26)],
  service: [{ start: '2022-11-15', end: null }], totals: { for: 0, against: 0, abstained: 0, present: 0, recorded: 0 },
  votes: [], replaced: [], roles: [], checked_on: null, older_checked_on: null, covered: true, role: null, in_government: false, government_titles: [], committees: [],
  photo: CREDIT, small_photo: '/api/pictures/bb.webp', photo_year: null,
}
const LOGO = { ...CREDIT, width: 200, height: 96, licence: 'Public domain', licence_url: null }
const PARTIES: Party[] = [{ name: 'אלף', logos: [] }, { name: 'בית', logos: [{ ...LOGO, address: '/api/pictures/c1.webp' }, { ...LOGO, address: '/api/pictures/c2.webp' }] }]
const profile = (member: Partial<Legislator> = {}, parties = PARTIES) =>
  render(<Routes><Route path="/legislators/:id" element={<LegislatorPage />} /></Routes>, '/legislators/1', null, [[['legislator', '1'], { ...MEMBER, ...member }], [['parties'], parties]])
const list = (members: Partial<Legislator>[], parties = PARTIES) =>
  render(<LegislatorsPage />, '/legislators', null, [[['legislators'], members.map((m) => ({ ...MEMBER, ...m }))], [['parties'], parties]])

it('says whose photo it is, with its year, licence and source', () => {
  const html = profile()
  expect(html).toContain('alt="דנה לוי"')
  for (const said of ['צלם לדוגמה', '2016', CREDIT.licence_url, CREDIT.source, 'התמונה נחתכה והוקטנה']) expect(html).toContain(said)
  const bare = profile({ photo: { ...CREDIT, author: null, year: null } })
  expect(bare).toContain('שם היוצר לא צוין במקור')
  expect(bare).toContain('שנת הצילום לא ידועה')
})

it('says how photos were matched, and where to write only when there is a contact', () => {
  expect(profile()).toContain('התמונות הותאמו לחברי הכנסת לפי הכתוב במקור.')
  expect(profile()).not.toContain('מצאת טעות?')
  site.contact = 'contact@example.com'
  expect(profile()).toContain('מצאת טעות? כתבו לנו: <bdi>contact@example.com</bdi>')
  expect(profile({ photo: null, small_photo: null })).not.toContain('מצאת טעות?')
  site.contact = null
})

it('has the same place for everyone without a photo, with nothing about them in it', () => {
  const place = (name: string) => /<div class="size-16.*?<\/div>/.exec(list([{ first_name: name, small_photo: null }]))![0]
  expect(place('דנה')).toBe(place('רון'))
  expect(place('דנה')).not.toMatch(/<img|<svg|דנה|לוי/)
  expect(profile({ photo: null, small_photo: null })).toContain('אין תמונה')
})

it('has the year under a photo of more than 15 years ago, and only there', () => {
  vi.setSystemTime('2026-12-28')
  for (const [year, shown] of [['1992', true], ['לפני 2010', true], ['2010', true], ['2011', false], ['2021–2024', false], [null, false]] as const) {
    expect(list([{ photo_year: year }]).includes('שנת הצילום: ')).toBe(shown)
  }
  vi.useRealTimers()
})

it('loads a photo of the list only when it comes into view', () => {
  const images = list([{}]).match(/<img[^>]*>/g)!
  expect(images.length).toBe(3)
  for (const image of images) expect(image).toContain('loading="lazy"')
})

it('has the same small photos in the list of an earlier Knesset', () => {
  const old = (id: number, small_photo: string | null, photo_year: string | null): AnyMember =>
    ({ id, first_name: 'יצחק', last_name: 'ישן', knessets: [{ term: 8, factions: ['המערך'] }], small_photo, photo_year })
  const html = render(<LegislatorsPage />, '/legislators?knesset=8', null, [[['legislators'], [MEMBER]], [['parties'], PARTIES],
    [['members'], [old(8, '/api/pictures/dd.webp', '1992'), old(9, null, null)]]])
  const [first, second] = html.split('legislators/9"')[0].split('legislators/8"')
  expect(first).toMatch(/<img src="\/api\/pictures\/dd.webp" alt=""[^>]*loading="lazy"/)
  expect(first).toContain('שנת הצילום: </span>1992')
  expect(second).toMatch(/<div class="size-16[^>]*><span aria-hidden="true">—/)
  expect(second).not.toMatch(/<img|שנת הצילום/)
})

it('has one label for a party of several names, the last party first', () => {
  expect(partiesOf(MEMBER.factions).map((p) => [p.name, p.periods.length])).toEqual([['בית', 2], ['אלף', 1]])
  const html = profile()
  // The name in the Knesset's records is still there.
  expect(html).toContain('בית בראשות גימל')
  expect(html.indexOf('c1.webp')).toBeLessThan(html.indexOf('c2.webp'))
})

it('writes the names alone where there are no logos, without a word about logos', () => {
  const none = PARTIES.map((p) => ({ ...p, logos: [] }))
  for (const html of [profile({}, none), list([{}], none)]) {
    expect(html).toContain('>בית</span>')
    expect(html).not.toContain('הלוגואים')
  }
  for (const html of [profile(), list([{}])]) expect(html).toContain('הלוגואים שייכים למפלגות, והשימוש בהם כאן הוא לזיהוי בלבד.')
})
