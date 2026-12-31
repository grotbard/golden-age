// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { OUR_SIDES } from '../lib/labels'
import { SessionProvider } from '../lib/session'
import type { Axis, LawDetail } from '../lib/types'
import { LawPage } from './LawPage'
import { LawsPage } from './LawsPage'
import { MethodPage } from './MethodPage'

// Made up, and only here.
const axis = (key: string): Axis => ({ key, name: `תחום ${key}`, negative_pole: `ראשון של ${key}`, positive_pole: `שני של ${key}`, statement: '', statement_sign: 1 } as Axis)
const SPECIAL = 'הסדר מיוחד ללומדי תורה'
const LEFT_MEANS = 'הצד שהחץ מצביע אליו בתחום הזה: ראשון של economy'
const WHERE = 'לאן החץ מצביע'
const AXES = [axis('economy'), axis('conscription')]
/** As the server has it: the end of the scale is called like its tag. */
const NAMED_ALIKE = [AXES[0], { ...AXES[1], positive_pole: SPECIAL }]
const LAW = {
  id: 7, title: 'חוק לדוגמה', term: 25, committee: null, published_at: '2024-01-01T00:00:00Z', analyzed_at: '2026-01-01T00:00:00Z', lean: 'left', score: -0.5, repeal: null, repeals: [], validity: null, domains: [],
  tags: [{ axis: 'economy', direction: -1, explanation: 'הסבר כלכלה', quote: 'ציטוט כלכלה' }, { axis: 'conscription', direction: 2, explanation: 'הסבר גיוס', quote: 'ציטוט גיוס' }],
  plain_summary: 'סיכום', official_summary: 'תקציר', initiative: null, source_url: 'https://x', documents: [], analysis_model: 'm', analysis_partial: false,
} as unknown as LawDetail

let root: Root
let asked: string[]
let axes: Axis[]
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  asked = []
  axes = AXES
  vi.stubGlobal('fetch', async (url: string) => {
    asked.push(url)
    const found: Record<string, unknown> = {
      '/api/axes': axes, '/api/laws/7': LAW, '/api/laws/summaries': {}, '/api/laws': [{ ...LAW, tags: LAW.tags.map(({ axis, direction }) => ({ axis, direction })) }],
    }
    return new Response(JSON.stringify(found[url] ?? {}), { status: url in found ? 200 : 401 })
  })
  // jsdom has no modal dialogs. The real one is checked in a browser.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new Event('close')) }
})
afterEach(() => {
  act(() => root.unmount())
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})
const settle = () => act(() => new Promise((done) => setTimeout(done, 40)))
async function open(address: string) {
  root = createRoot(document.body.appendChild(document.createElement('div')))
  act(() => root.render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[address]}><SessionProvider><Routes>
        <Route path="/laws" element={<LawsPage />} /><Route path="/laws/:id" element={<LawPage />} /><Route path="/method" element={<MethodPage />} />
      </Routes></SessionProvider></MemoryRouter>
    </QueryClientProvider>,
  ))
  await settle()
}
const box = () => document.querySelector('dialog')
/** As a screen reader says it: the words, and the names of the arrows. */
const nameOf = (el: Element) => [el.textContent!.trim(), ...[...el.querySelectorAll('svg[role=img]')].map((a) => a.getAttribute('aria-label'))].filter(Boolean).join(' ')
async function press(name: string, within: ParentNode = document) {
  await act(async () => [...within.querySelectorAll('button')].find((b) => nameOf(b) === name)!.click())
  await settle()
}

it('opens the reasons from the arrow of the law in the list, area by area', async () => {
  await open('/laws')
  // Nothing about one law is asked for until someone taps.
  expect(asked).not.toContain('/api/laws/7')
  await press('שמאל, 0.5')
  const said = box()!.textContent!
  expect(said).toContain(`${WHERE}כלכלה במידה מוגבלתהסבר כלכלה„ציטוט כלכלה”${LEFT_MEANS}${OUR_SIDES}`)
  expect(nameOf(box()!.querySelector('h3')!)).toBe('כלכלה שמאל, 0.5')
  expect(said).not.toMatch(/ימין|שמאל/)
  // It has a tag of its own.
  expect(said).not.toContain('הסבר גיוס')
  await press('סגירה', box()!)
  expect(box()).toBeNull()
})

it('opens the definitions, the explanation and the quote from the label of an area', async () => {
  await open('/laws/7')
  await press('כלכלה שמאל, 0.5')
  const said = box()!.textContent!
  expect(said).not.toMatch(/ימין|שמאל/)
  for (const part of [WHERE, 'במידה מוגבלת', 'הסבר כלכלה', 'ציטוט כלכלה', OUR_SIDES]) expect(said).toContain(part)
  // Both definitions, each once and after the quote, the side of the law first.
  expect(said).toContain(`ציטוט כלכלה”${LEFT_MEANS}הצד השני בתחום הזה: שני של economy${OUR_SIDES}`)
  expect(said.split('ראשון של economy')).toHaveLength(2)
  expect(said.split('שני של economy')).toHaveLength(2)
  await press('סגירה', box()!)
  expect(box()).toBeNull()
})

it('never says left or right about conscription', async () => {
  await open('/laws')
  await press(SPECIAL)
  expect(box()!.textContent).toContain('הסבר גיוס')
  expect(box()!.textContent).not.toMatch(/ימין|שמאל|החץ|הצד/)
  // Its window keeps the two ends beside each other.
  expect([...box()!.querySelectorAll('dl > div')].map((one) => one.textContent)).toEqual([`${SPECIAL}שני של conscription`, 'שוויון בגיוסראשון של conscription'])
})

it('says how clear the direction of every area is on the page of the law', async () => {
  await open('/laws/7')
  const said = document.body.textContent!
  expect(said).toContain('הכיוון של החוק בכל תחום')
  // The label with its strength, the reason, the quote, and only then what the side means.
  expect(said).toContain(`כלכלה במידה מוגבלתהסבר כלכלה„ציטוט כלכלה”${LEFT_MEANS}`)
  expect(said).toContain(`${SPECIAL}באופן ברור: שני של conscriptionהסבר גיוס„ציטוט גיוס”`)
  // For screen readers, beside the drawing of the main topic.
  expect(document.querySelector('figure .sr-only')!.textContent).toBe(`${SPECIAL}, באופן ברור`)
  expect(said).not.toContain('לכיוון')
  expect(said.match(/הסבר כלכלה/g)).toHaveLength(1)
})

it('says the strength once beside the views of the visitor, and whose sides they are', async () => {
  const stored: Record<string, string> = { golden_positions: JSON.stringify({ economy: { position: 2, importance: 1 } }) }
  vi.stubGlobal('localStorage', { getItem: (key: string) => stored[key] ?? null, setItem: () => {}, removeItem: () => {} })
  await open('/laws/7')
  const said = document.body.textContent!
  expect(said).toContain(`במידה מוגבלתהסבר כלכלה„ציטוט כלכלה”${LEFT_MEANS}`)
  expect(said).not.toContain('לכיוון')
  expect(said).toContain('באופן ברור: שני של conscription')
  expect(said.match(/במידה מוגבלת/g)).toHaveLength(1)
  expect([...document.querySelectorAll('section')].find((part) => part.textContent!.startsWith('מה זה אומר לגביך'))!.textContent).not.toMatch(/שינוי מוגבל|שינוי מרכזי/)
  expect(said.split(OUR_SIDES)).toHaveLength(2)
})

it('names a direction once when its tag and the end of the scale are called the same', async () => {
  axes = NAMED_ALIKE
  await open('/laws/7')
  const directions = [...document.querySelectorAll('section')].find((part) => part.textContent!.startsWith('הכיוון של החוק'))!
  expect(directions.textContent!.split(SPECIAL)).toHaveLength(2)
  expect(directions.textContent).toContain(`${SPECIAL}באופן ברורהסבר גיוס`)
  await press(SPECIAL)
  // The name of the window, and once among the two ends.
  expect(box()!.textContent!.split(SPECIAL)).toHaveLength(3)
  expect(box()!.textContent).toContain('ראשון של conscription')
})

it('names it once beside the views of the visitor too', async () => {
  axes = NAMED_ALIKE
  const stored: Record<string, string> = { golden_positions: JSON.stringify({ conscription: { position: 2, importance: 1 } }) }
  vi.stubGlobal('localStorage', { getItem: (key: string) => stored[key] ?? null, setItem: () => {}, removeItem: () => {} })
  await open('/laws/7')
  const mine = [...document.querySelectorAll('section')].find((part) => part.textContent!.startsWith('מה זה אומר לגביך'))!
  expect(mine.textContent!.split(SPECIAL)).toHaveLength(2)
  expect(mine.textContent).toContain('באופן ברורהסבר גיוס')
})

it('has every definition on the method page', async () => {
  await open('/method')
  const rows = [...document.querySelectorAll('table tr')].map((r) => [...r.children].map((c) => c.textContent))
  expect(rows).toEqual([['תחום', 'ימין', 'שמאל'], ['תחום economy', 'שני של economy', 'ראשון של economy']])
  expect(document.body.textContent).toContain('„תחום conscription” הוא נושא שאנחנו לא מסמנים בו ימין או שמאל')
})

it('says that punishment counts as security, under the two definitions of that area', async () => {
  const PUNISHMENT = 'גם שינוי בעונשים נחשב כאן'
  const SECURITY = axis('security_liberties')
  axes = [SECURITY]
  await open('/method')
  const rows = [...document.querySelectorAll('table tr')].map((r) => [...r.children].map((c) => c.textContent))
  expect(rows).toEqual([['תחום', 'ימין', 'שמאל'], [SECURITY.name, SECURITY.positive_pole, SECURITY.negative_pole], [expect.stringContaining(PUNISHMENT)]])
})
