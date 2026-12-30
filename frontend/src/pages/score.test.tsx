// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { signed } from '../lib/labels'
import { clearListState } from '../lib/listState'
import { byScore, groupInWords, scoreInWords } from '../lib/score'
import { SessionProvider } from '../lib/session'
import type { Law, Lean, Tag } from '../lib/types'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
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
const SPECIAL = 'הסדר מיוחד ללומדי תורה'
const BOTH = 'גם ימין וגם שמאל'

let root: Root | undefined
let asked: string[]
let address: string
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  asked = []
  sessionStorage.clear()
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  vi.stubGlobal('fetch', async (url: string) => {
    asked.push(url)
    const found: Record<string, unknown> = { '/api/laws': LAWS, '/api/laws/summaries': { 2: { official: 'תקציר' } }, '/api/axes': [] }
    for (const one of LAWS) found[`/api/laws/${one.id}`] = { ...one, documents: [], plain_summary: 'סיכום', official_summary: 'תקציר' }
    return new Response(JSON.stringify(found[url] ?? {}), { status: url in found ? 200 : 401 })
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
        <Route path="/laws" element={<LawsPage />} /><Route path="/laws/:id" element={<LawPage />} /><Route path="/method" element={<MethodPage />} />
      </Routes></SessionProvider></MemoryRouter>
    </QueryClientProvider>,
  ))
  await settle()
}
const plain = (text: string) => text.replace(/[\u2066\u2069]/g, '')
const shown = () => [...document.querySelectorAll('article h3')].map((h) => Number(h.textContent!.match(/\d+/)![0]))
const row = (id: number) => plain([...document.querySelectorAll('article')].find((a) => a.querySelector('h3')!.textContent === `חוק מספר ${id}`)!.textContent!)
async function press(group: string, name: string) {
  const button = [...document.querySelectorAll(`[aria-label="${group}"] button`)].find((b) => plain(b.textContent!).replace('✓', '').startsWith(name)) as HTMLElement
  await act(async () => button.click())
}
async function sort(value: string) {
  const menu = document.querySelector<HTMLSelectElement>('#order')!
  await act(async () => { menu.value = value; menu.dispatchEvent(new Event('change', { bubbles: true })) })
}

it('keeps the sign of a number before it, in a piece of its own that reads from left to right', () => {
  expect([-1, -0.5, 0, 0.5, 1].map(signed)).toEqual(['\u2066−1\u2069', '\u2066−0.5\u2069', '\u20660\u2069', '\u2066+0.5\u2069', '\u2066+1\u2069'])
  expect(LAWS.map(groupInWords)).toEqual([
    'אין תקציר רשמי לנתח', 'עוד לא נותח', '\u20660\u2069 · לא מצאנו כיוון', 'ימין \u2066+1\u2069', 'גיוס ושירות, בלי ימין או שמאל', BOTH,
    'שמאל \u2066−0.5\u2069', 'ימין \u2066+0.5\u2069', 'שמאל \u2066−1\u2069'])
  expect(LAWS.filter((one) => scoreInWords(one) === null).map((one) => one.id)).toEqual([1, 2, 5, 6])
})

it('sorts both ways, with those that have no number last and in the same order', () => {
  const ids = (order: 'left' | 'right') => byScore(LAWS.map((one) => ({ law: one })), order).map((r) => r.law.id)
  expect(ids('left')).toEqual([9, 7, 3, 8, 4, 6, 5, 2, 1])
  expect(ids('right')).toEqual([4, 8, 3, 7, 9, 6, 5, 2, 1])
})

it('marks every law in the list', async () => {
  await open('/laws')
  expect(row(4)).toContain('ימין +1')
  expect(row(8)).toContain('ימין +0.5')
  expect(row(7)).toContain('שמאל −0.5')
  expect(row(9)).toContain('שמאל −1')
  expect(row(3)).toContain('0 · לא מצאנו כיוון')
  // A tie has no number, and no area stands in the list.
  expect(row(6)).toContain(BOTH)
  expect(row(6)).not.toMatch(/[−+]/)
  expect(document.body.textContent).not.toMatch(/כלכלה: |רווחה ומיסים: /)
  // One label for each, before the topics and bigger than any other tag.
  expect(document.querySelectorAll('article button.text-lg')).toHaveLength(5)
  // Never like a 0.
  expect(row(2)).toContain('עוד לא נותח')
  expect(row(1)).toContain('אין תקציר רשמי לנתח')
  for (const id of [1, 2]) expect(row(id).replace(/\d+ בינו׳ 2026/, '')).not.toMatch(/ימין|שמאל|כיוון|0/)
  // Conscription in its own words, alone or beside another area's score.
  expect(row(5)).toContain(SPECIAL)
  expect(row(5)).not.toMatch(/ימין|שמאל|כיוון|[−+]/)
  expect(row(7)).toContain(SPECIAL)
})

it('filters by side and score, and finds a tie under both sides', async () => {
  await open('/laws')
  await press('ימין או שמאל', 'שמאל')
  expect(shown()).toEqual([6, 7, 9])
  await press('ימין או שמאל', 'ימין')
  expect(shown()).toEqual([4, 6, 8])
  await press('ציון', '+0.5')
  expect(shown()).toEqual([8])
  await press('ימין או שמאל', 'ימין')
  await press('ציון', '0')
  expect(shown()).toEqual([3])
})

it('shows both filters in the colours of the label, and marks the chosen one without colour too', async () => {
  await open('/laws')
  const chips = (group: string) => [...document.querySelectorAll<HTMLElement>(`[aria-label="${group}"] button`)]
  const colours = (group: string) => chips(group).map((b) => b.style.backgroundColor)
  const [right, lightRight, none, lightLeft, left] = colours('ציון')
  expect(new Set(colours('ציון')).size).toBe(5)
  expect([right, left]).toEqual(['rgb(21, 77, 233)', 'rgb(200, 16, 46)'])
  expect([lightRight, lightLeft]).not.toContain(none)
  expect(colours('ימין או שמאל')).toEqual([right, none, left])
  // Right after the search, before every other filter.
  expect(document.querySelector('[role=search]')!.nextElementSibling!.getAttribute('aria-label')).toBe('ימין או שמאל')
  await press('ימין או שמאל', 'שמאל')
  expect(chips('ימין או שמאל').map((b) => [b.getAttribute('aria-pressed'), b.textContent!.startsWith('✓'), b.className.includes('ring-offset-2')])).toEqual([
    ['false', false, false], ['false', false, false], ['true', true, true]])
})

it('puts the groups as headings when sorted by score', async () => {
  await open('/laws')
  await sort('left')
  expect([...document.querySelectorAll('section h2')].map((h) => plain(h.textContent!))).toEqual([
    'שמאל −1', 'שמאל −0.5', '0 · לא מצאנו כיוון', 'ימין +0.5', 'ימין +1', BOTH, 'גיוס ושירות, בלי ימין או שמאל', 'עוד לא נותח', 'אין תקציר רשמי לנתח'])
  await sort('')
  expect(document.querySelectorAll('section h2')).toHaveLength(1)
})

it('tells nobody which side was looked for, and forgets it with the views', async () => {
  await open('/laws')
  const before = [...asked]
  await press('ימין או שמאל', 'שמאל')
  await press('ציון', '−1')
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

it.each([[4, 'ימין +1'], [9, 'שמאל −1'], [3, '0 · לא מצאנו כיוון'], [6, BOTH]])('says the score on the page of law %i', async (id, words) => {
  await open(`/laws/${id}`)
  const header = document.querySelector('article header')!
  expect(plain(header.textContent!)).toContain(words)
  expect(header.querySelector('a[href="/method#score"]')).not.toBeNull()
})

it('says on its page where a law goes to the other side', async () => {
  await open('/laws/4')
  expect(plain(document.querySelector('article header')!.textContent!)).toContain('בתחום „סביבה”: שמאל −0.5; בתחום „רווחה ומיסים”: שמאל −0.5')
})

it('says it of no law that goes one way, nor of a tie', async () => {
  for (const id of [9, 6]) {
    await open(`/laws/${id}`)
    expect(document.querySelector('article header')!.textContent).not.toContain('בתחום')
    act(() => root!.unmount())
  }
})

it('opens the reasons of a tie, both sides of it', async () => {
  await open('/laws/6')
  await act(async () => document.querySelector<HTMLElement>('article header button.text-lg')!.click())
  await settle()
  const said = plain(document.querySelector('dialog')!.textContent!)
  for (const one of ['ימין, במידה מוגבלת (+0.5)', 'שמאל, במידה מוגבלת (−0.5)']) expect(said).toContain(one)
})

it.each([2, 5])('gives law %i no score on its page', async (id) => {
  await open(`/laws/${id}`)
  expect(document.querySelector('a[href="/method#score"]')).toBeNull()
})

it('explains every score, and never that a law without an analysis has 0', async () => {
  await open('/method')
  const said = plain(document.querySelector('#score')!.textContent!)
  for (const one of ['−1החוק', '−0.5החוק', '0ניתחנו', '+0.5החוק', '+1החוק', 'בבינה מלאכותית', 'התקציר הרשמי', 'אין ציון.']) expect(said).toContain(one)
  expect(plain(document.body.textContent!)).not.toContain('ממוצע')
})
