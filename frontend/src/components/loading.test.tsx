// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '../lib/api'
import { again, retry } from '../lib/retry'
import { SessionProvider } from '../lib/session'
import { HomePage } from '../pages/HomePage'
import { LawsPage } from '../pages/LawsPage'

vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
let root: Root
let laws: () => Promise<Response>
const text = () => document.body.textContent!
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
async function open(page: 'home' | 'laws') {
  root = createRoot(document.body.appendChild(document.createElement('div')))
  const client = new QueryClient({ defaultOptions: { queries: { retry, refetchInterval: again } } })
  await act(async () => root.render(
    <QueryClientProvider client={client}>
      <MemoryRouter><SessionProvider>{page === 'home' ? <HomePage /> : <LawsPage />}</SessionProvider></MemoryRouter>
    </QueryClientProvider>))
  await pass(50)
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('fetch', (url: string) =>
    url.endsWith('/api/laws') ? laws()
      : url.endsWith('/api/laws/summaries') ? Promise.resolve(Response.json({}))
      : Promise.resolve(Response.json({ detail: 'x' }, { status: 404 })))
})
afterEach(async () => {
  await act(async () => root.unmount())
  document.body.innerHTML = ''
  vi.useRealTimers()
})

it.each(['home', 'laws'] as const)('says that the laws are loading, and after a while why (%s)', async (page) => {
  laws = () => new Promise(() => {})
  await open(page)
  expect(text()).toContain('טוען את החוקים…')
  expect(text()).not.toContain('מתעורר')
  await pass(6000)
  expect(text()).toContain('ייתכן שהאתר מתעורר')
  expect(text()).not.toMatch(/אין חוקים|0 חוקים|עוד לא נטענו/)
})

it.each(['home', 'laws'] as const)('says that it failed, and tries again by itself (%s)', async (page) => {
  laws = async () => new Response('', { status: 502 })
  await open(page)
  await pass(2000)
  expect(text()).toContain('לא הצלחנו לטעון את החוקים.')
  expect(text()).toContain('ננסה שוב מעצמנו')
  laws = async () => Response.json([{ id: 1, title: 'חוק שהגיע', term: 25, published_at: '2024-01-02T00:00:00Z' }])
  await pass(12_000)
  expect(text()).not.toContain('לא הצלחנו')
  if (page === 'laws') expect(text()).toContain('חוק שהגיע')
})

it.each(['home', 'laws'] as const)('an empty site is not a search without results (%s)', async (page) => {
  laws = async () => Response.json([])
  await open(page)
  expect(text()).toContain('החוקים עוד לא נטענו לאתר.')
  expect(text()).not.toContain('אין חוקים שמתאימים')
})

it('does not ask again for what is not there', () => {
  const after = (status: string, error: unknown) => again({ state: { status, error } } as never)
  expect([after('success', null), after('error', new ApiError('', 404))]).toEqual([false, false])
  expect(after('error', new ApiError('', 503))).toBe(10_000)
})
