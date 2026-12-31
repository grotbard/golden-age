// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { clearListState } from '../lib/listState'
import { byScore, headingOf, markOf } from '../lib/score'
import { SessionProvider } from '../lib/session'
import type { Law, Lean, Tag } from '../lib/types'
import { HomePage } from './HomePage'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
import { LegislatorPage } from './LegislatorPage'
import { MethodPage } from './MethodPage'

// Made up, and only here. In the order of the list: the newest first.
const law = (id: number, lean: Lean | undefined, score: number | undefined, tags: Tag[] = []) => ({
  id, title: `חוק מספר ${id}`, term: 25, committee: null, published_at: '2026-01-01T00:00:00Z', tags, lean, score, repeal: null, repeals: [], domains: [], validity: null,
  analyzed_at: lean && lean !== 'not_analysed' ? '2026-01-02T00:00:00Z' : null,
}) as Law
const TIED: Tag[] = [{ axis: 'economy', direction: 1 }, { axis: 'welfare', direction: -1 }]
const MIXED: Tag[] = [{ axis: 'economy', direction: 2 }, { axis: 'environment', direction: -1 }, { axis: 'welfare', direction: -1 }]
const LAWS = [
  law(1, undefined, undefined), law(2, 'not_analysed', undefined), law(3, 'none', 0), { ...law(4, 'right', 1, MIXED), against: ['environment', 'welfare'] },
  law(5, 'own_words', undefined, [{ axis: 'conscription', direction: 2 }]), law(6, 'tie', undefined, TIED),
  law(7, 'left', -0.5, [{ axis: 'welfare', direction: -1 }, { axis: 'conscription', direction: 2 }]), law(8, 'right', 0.5, [{ axis: 'economy', direction: 1 }]), law(9, 'left', -1, [{ axis: 'economy', direction: -2 }]),
]
const AXES = ['economy', 'welfare', 'environment', 'conscription'].map((key) => ({ key, name: `תחום ${key}`, negative_pole: `ראשון של ${key}`, positive_pole: `שני של ${key}`, statement: '', statement_sign: 1 }))
const MEMBER = {
  id: 5, first_name: 'א', last_name: 'ב', committees: [], factions: [], service: [], roles: [], replaced: [], government_titles: [],
  totals: { for: 9, against: 0, abstained: 0, present: 0, recorded: 9 }, held: 9, older_checked_on: null, covered: true,
  votes: LAWS.map(({ id, title }) => ({ law_id: id, title, date: '2026-01-01', result: 'for' })),
}
const SPECIAL = 'הסדר מיוחד ללומדי תורה'
const BOTH = 'גם ימין וגם שמאל'
const NONE = 'לא מצאנו כיוון'

let root: Root | undefined
let asked: string[]
let address: string
let example: number | null
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  asked = []
  example = null
  sessionStorage.clear()
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  vi.stubGlobal('fetch', async (url: string) => {
    asked.push(url)
    const found: Record<string, unknown> = { '/api/laws': LAWS, '/api/laws/summaries': { 2: { official: 'תקציר' }, 4: { plain: 'סיכום' } }, '/api/axes': AXES }
    for (const one of LAWS) found[`/api/laws/${one.id}`] = { ...one, tags: one.tags.map((t) => ({ ...t, explanation: 'הסבר', quote: 'תקציר' })), documents: [], plain_summary: 'סיכום', official_summary: 'תקציר' }
    found['/api/laws/example'] = example && found[`/api/laws/${example}`]
    found['/api/legislators/5'] = MEMBER
    return new Response(JSON.stringify(url in found ? found[url] : {}), { status: url in found ? 200 : 401 })
  })
})
afterEach(() => {
  act(() => root?.unmount())
  root = undefined
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})
const settle = () => act(() => new Promise((done) => setTimeout(done, 40)))
const Address = () => { address = useLocation().pathname + useLocation().search; return null }
async function open(at: string) {
  root = createRoot(document.body.appendChild(document.createElement('div')))
  act(() => root!.render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[at]}><Address /><SessionProvider><Routes>
        <Route path="/" element={<HomePage />} /><Route path="/legislators/:id" element={<LegislatorPage />} /><Route path="/laws" element={<LawsPage />} /><Route path="/laws/:id" element={<LawPage />} /><Route path="/method" element={<MethodPage />} />
      </Routes></SessionProvider></MemoryRouter>
    </QueryClientProvider>,
  ))
  await settle()
}
/** The names of the arrows in a part of the page, in order. */
const arrows = (part: ParentNode = document) => [...part.querySelectorAll('svg[role=img]')].map((a) => a.getAttribute('aria-label')!)
/** What can be seen: without the words that only a screen reader says. */
function seen(): string {
  const page = document.body.cloneNode(true) as HTMLElement
  page.querySelectorAll('.sr-only').forEach((one) => one.remove())
  return page.textContent!
}
const shown = () => [...document.querySelectorAll('article h3')].map((h) => Number(h.textContent!.match(/\d+/)![0]))
const article = (id: number) => [...document.querySelectorAll('article')].find((a) => a.querySelector('h3')!.textContent === `חוק מספר ${id}`)!
const row = (id: number) => article(id).textContent!
async function press(group: string, name: string) {
  const button = [...document.querySelectorAll<HTMLElement>(`[aria-label="${group}"] button`)].find((b) => arrows(b)[0] === name)!
  await act(async () => button.click())
}
async function sort(value: string) {
  const menu = document.querySelector<HTMLSelectElement>('#order')!
  await act(async () => { menu.value = value; menu.dispatchEvent(new Event('change', { bubbles: true })) })
}

it('has an arrow only for a law with a direction, a dot for one without, and a heading for every kind', () => {
  expect(LAWS.map(markOf)).toEqual([null, null, 0, 1, null, 'tie', -0.5, 0.5, -1])
  expect(LAWS.map((one) => headingOf(one).text)).toEqual([
    'אין תקציר רשמי לנתח', 'עוד לא נותח', 'לא מצאנו כיוון', 'באופן ברור', 'גיוס ושירות, בלי חץ', 'לשני הצדדים', 'במידה מוגבלת', 'במידה מוגבלת', 'באופן ברור'])
  expect(new Set(LAWS.map((one) => headingOf(one).key)).size).toBe(LAWS.length)
})

it('sorts both ways, with those that have no number last and in the same order', () => {
  const ids = (order: 'left' | 'right') => byScore(LAWS.map((one) => ({ law: one })), order).map((r) => r.law.id)
  expect(ids('left')).toEqual([9, 7, 3, 8, 4, 6, 5, 2, 1])
  expect(ids('right')).toEqual([4, 8, 3, 7, 9, 6, 5, 2, 1])
})

it('marks every law in the list, with nothing beside the arrow', async () => {
  await open('/laws')
  const marks = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((id) => arrows(article(id)))
  expect(marks).toEqual([[], [], [NONE], ['ימין, 1'], [], [BOTH], ['שמאל, 0.5'], ['ימין, 0.5'], ['שמאל, 1']])
  for (const id of [3, 6, 8, 9]) expect(row(id)).toBe(`חוק מספר ${id}1 בינו׳ 2026`)
  // The arrow opens the reasons, and comes first in its row. A dot has none.
  expect(article(4).querySelector('h3 + div button')!.getAttribute('aria-haspopup')).toBe('dialog')
  expect(article(7).querySelector('h3 + div')!.firstElementChild!.querySelector('svg')).not.toBeNull()
  expect(article(3).querySelector('button')).toBeNull()
  // Never like a law without a direction.
  expect(row(2)).toContain('עוד לא נותח')
  expect(row(1)).toContain('אין תקציר רשמי לנתח')
  // Conscription in its own words, alone or beside another area's arrow.
  for (const id of [5, 7]) expect(row(id)).toContain(SPECIAL)
})

const WORDS = /ימין|שמאל/
it.each(['/', '/laws', '/legislators/5', '/laws/3', '/laws/4', '/laws/5', '/laws/6', '/laws/7'])('shows neither of the two words on %s, nor in its windows', async (at) => {
  example = 4
  await open(at)
  expect(seen().length).toBeGreaterThan(100)
  expect(seen()).not.toMatch(WORDS)
  if (at === '/laws') await sort('left')
  expect(seen()).not.toMatch(WORDS)
  for (const button of document.querySelectorAll<HTMLElement>('button[aria-haspopup=dialog]')) {
    await act(async () => button.click())
    await settle()
    expect(document.querySelector('dialog')!.textContent).toContain('הסבר')
    expect(seen()).not.toMatch(WORDS)
    // Nor as a tooltip.
    expect(document.querySelector('[title], svg title')).toBeNull()
    await act(async () => { document.querySelector('dialog')!.dispatchEvent(new Event('close')) })
  }
})

it.each([['/laws', null], ['/', null], ['/', 4]] as const)('explains the arrow once on %s, with the example %s', async (at, id) => {
  example = id
  await open(at)
  const links = document.querySelectorAll('a[href="/method#score"]')
  expect([...links].map((a) => a.textContent)).toEqual(['מה החץ אומר'])
  // Near the first arrow of a law: nothing of another law stands between.
  const first = document.querySelector(id ? 'section svg[role=img]' : 'article svg[role=img]')!
  expect(Boolean(first.compareDocumentPosition(links[0]) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(Boolean(id))
})

it('filters by side and score, and finds a tie under both sides', async () => {
  await open('/laws')
  await press('כיוון', 'שמאל, 1')
  expect(shown()).toEqual([6, 7, 9])
  await press('כיוון', 'ימין, 1')
  expect(shown()).toEqual([4, 6, 8])
  await press('אורך החץ', 'ימין, 0.5')
  expect(shown()).toEqual([8])
  await press('כיוון', 'ימין, 1')
  await press('אורך החץ', NONE)
  expect(shown()).toEqual([3])
})

it('shows the arrows themselves in both filters, with their counts, and marks the chosen one without colour too', async () => {
  await open('/laws')
  const chips = (group: string) => [...document.querySelectorAll<HTMLElement>(`[aria-label="${group}"] button`)]
  const all = (group: string) => chips(group).map((b) => [arrows(b)[0], b.textContent!.trim()])
  // The right one on the right, where a Hebrew page starts. The tie is counted on both sides.
  expect(all('כיוון')).toEqual([['ימין, 1', '3'], [NONE, '1'], ['שמאל, 1', '3']])
  expect(all('אורך החץ')).toEqual([['ימין, 1', '1'], ['ימין, 0.5', '1'], [NONE, '1'], ['שמאל, 0.5', '1'], ['שמאל, 1', '1']])
  // Right after the search, before every other filter.
  expect(document.querySelector('[role=search]')!.nextElementSibling!.getAttribute('aria-label')).toBe('כיוון')
  await press('כיוון', 'שמאל, 1')
  expect(chips('כיוון').map((b) => [b.getAttribute('aria-pressed'), b.textContent!.startsWith('✓'), b.className.includes('ring-offset-2')])).toEqual([
    ['false', false, false], ['false', false, false], ['true', true, true]])
})

it('puts the groups as headings when sorted by score', async () => {
  await open('/laws')
  await sort('left')
  const heads = [...document.querySelectorAll('section h2')]
  expect(heads.map((h) => [arrows(h)[0], h.textContent!.trim()])).toEqual([
    ['שמאל, 1', 'באופן ברור'], ['שמאל, 0.5', 'במידה מוגבלת'], [NONE, NONE], ['ימין, 0.5', 'במידה מוגבלת'], ['ימין, 1', 'באופן ברור'],
    [BOTH, 'לשני הצדדים'], [undefined, 'גיוס ושירות, בלי חץ'], [undefined, 'עוד לא נותח'], [undefined, 'אין תקציר רשמי לנתח']])
  await sort('')
  expect(document.querySelectorAll('section h2')).toHaveLength(1)
})

it('tells nobody which side was looked for, and forgets it with the views', async () => {
  await open('/laws')
  const before = [...asked]
  await press('כיוון', 'שמאל, 1')
  await press('אורך החץ', 'שמאל, 1')
  await sort('right')
  await settle()
  expect(shown()).toEqual([9])
  expect(asked).toEqual(before)
  expect(address).toBe('/laws')
  // Still there after a visit to a law.
  act(() => root!.unmount())
  await open('/laws')
  expect(shown()).toEqual([9])
  act(() => root!.unmount())
  clearListState()
  await open('/laws')
  expect(shown()).toHaveLength(9)
})

it.each([[4, ['ימין, 1']], [9, ['שמאל, 1']], [3, [NONE]], [6, [BOTH]]])('shows the arrow on the page of law %i, and what it means', async (id, names) => {
  await open(`/laws/${id}`)
  const header = document.querySelector('article header')!
  expect(arrows(header).slice(0, 1)).toEqual(names)
  expect(header.querySelector('a[href="/method#score"]')!.textContent).toBe('מה החץ אומר')
})

it('gives every area of a law its own arrow on its page', async () => {
  await open('/laws/4')
  const areas = [...document.querySelectorAll('article header [aria-label="כיוונים"] button')]
  expect(areas.map((b) => [b.textContent!.trim(), arrows(b)[0]])).toEqual([['כלכלה', 'ימין, 1'], ['סביבה', 'שמאל, 0.5'], ['רווחה ומיסים', 'שמאל, 0.5']])
})

it('opens the reasons of a tie, both sides of it', async () => {
  await open('/laws/6')
  await act(async () => document.querySelector<HTMLElement>('article header button')!.click())
  await settle()
  const box = document.querySelector('dialog')!
  expect(box.querySelector('h2')!.textContent).toBe('לאן החץ מצביע')
  expect(arrows(box)).toEqual(['ימין, 0.5', 'שמאל, 0.5'])
})

it.each([2, 5])('gives law %i no arrow on its page', async (id) => {
  await open(`/laws/${id}`)
  expect(document.querySelector('a[href="/method#score"]')).toBeNull()
})

it('explains every arrow, and never that a law without an analysis has a dot', async () => {
  await open('/method')
  const part = document.querySelector('#score')!
  expect(arrows(part)).toEqual(['שמאל, 1', 'שמאל, 0.5', NONE, 'ימין, 0.5', 'ימין, 1', BOTH])
  for (const one of ['שמאלה, באופן ברור', 'ימינה, במידה מוגבלת', 'חץ ארוך', 'חץ קצר', 'בבינה מלאכותית', 'התקציר הרשמי', 'אין סימן.']) expect(part.textContent).toContain(one)
  expect(document.body.textContent).not.toMatch(/ממוצע|צבע חזק|צבע בהיר/)
})
