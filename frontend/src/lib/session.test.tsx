// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Positions } from './types'

/**
 * Several tabs of one browser. Each has its own copy of the site's code and its
 * own page; they share the cookie, localStorage and the news between them.
 */
const DANA = { id: 1, email: 'dana@example.com', full_name: 'Dana' }
const NOAM = { id: 2, email: 'noam@example.com', full_name: 'Noam' }
const MINE: Positions = { economy: { position: 2, importance: 1 } }
const OTHER: Positions = { economy: { position: -2, importance: 1 } }

/** The server: who the cookie belongs to, and what every account holds. */
let cookie: typeof DANA | null
let saved: Record<number, Positions>
/** Requests that fail: an error status, or 0 for no connection. */
let broken: Record<string, number>
let tabs: Root[]

async function server(url: string, init?: RequestInit) {
  const call = `${init?.method ?? 'GET'} ${url}`
  const answer = (status: number, body: unknown = null) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  if (broken[call] === 0) throw new TypeError('Failed to fetch')
  if (broken[call]) return answer(broken[call], {})
  if (url === '/api/auth/config') return answer(200, { google_enabled: true })
  if (call === 'POST /api/auth/logout') {
    cookie = null
    return answer(204)
  }
  if (!cookie) return answer(401, { detail: 'Not authenticated' })
  const { id } = cookie
  switch (call) {
    case 'GET /api/auth/me': return answer(200, cookie)
    case 'GET /api/profile': return answer(200, saved[id] ? { positions: saved[id] } : null)
    case 'PUT /api/profile': saved[id] = JSON.parse(String(init?.body)).positions; return answer(200, {})
    case 'DELETE /api/profile': delete saved[id]; return answer(204)
    case 'DELETE /api/auth/me': delete saved[id]; cookie = null; return answer(204)
  }
  throw new Error(`Unexpected ${call}`)
}

/** Long enough for the news to arrive and for the answers that follow it. */
const settle = () => act(() => new Promise((done) => setTimeout(done, 60)))

async function openTab(address = '/views') {
  vi.resetModules()
  const { SessionProvider, useSession } = await import('./session')
  const { LoginPage } = await import('../pages/LoginPage')
  window.history.replaceState(null, '', address)
  let session!: ReturnType<typeof useSession>
  const Look = () => {
    session = useSession()
    return null
  }
  const root = createRoot(document.body.appendChild(document.createElement('div')))
  tabs.push(root)
  act(() => root.render(
    <BrowserRouter><SessionProvider><Look />{address.startsWith('/login') && <LoginPage />}</SessionProvider></BrowserRouter>,
  ))
  await settle()
  return {
    get now() { return session },
    get who() { return session.user?.full_name ?? null },
    async does(action: (s: typeof session) => unknown) {
      let error: unknown
      await act(async () => { await Promise.resolve(action(session)).catch((e) => { error = e }) })
      await settle()
      return error
    },
  }
}
const lookAgain = async () => {
  document.dispatchEvent(new Event('visibilitychange'))
  await settle()
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', server)
  vi.spyOn(console, 'error').mockImplementation(() => {})
  // Newer versions of Node have a localStorage of their own, which hides the page's.
  const page = (globalThis as unknown as { jsdom: { window: Window } }).jsdom.window
  vi.stubGlobal('localStorage', page.localStorage)
  vi.stubGlobal('sessionStorage', page.sessionStorage)
  localStorage.clear()
  sessionStorage.clear()
  cookie = DANA
  saved = { 1: MINE }
  broken = {}
  tabs = []
})
afterEach(() => {
  act(() => tabs.forEach((root) => root.unmount()))
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('clears every tab when one signs out', async () => {
  const [a, b] = [await openTab(), await openTab()]
  expect([b.who, b.now.positions]).toEqual(['Dana', MINE])
  const form = b.now.epoch
  await a.does((s) => s.logout())
  for (const tab of [a, b]) expect([tab.who, tab.now.positions]).toEqual([null, null])
  expect(b.now.epoch, 'a form in the other tab starts again').not.toBe(form)
})

it('clears the other tab even when the server stops answering', async () => {
  const [a, b] = [await openTab(), await openTab()]
  broken['GET /api/auth/me'] = 0
  await a.does((s) => s.logout())
  expect([b.who, b.now.positions]).toEqual([null, null])
})

it.each([500, 0])('says when signing out failed (%s), and signs nobody out', async (status) => {
  const [a, b] = [await openTab(), await openTab()]
  broken['POST /api/auth/logout'] = status
  await a.does((s) => s.logout())
  expect([a.now.logoutFailed, a.who, b.who]).toEqual([true, 'Dana', 'Dana'])
  broken = {}
  await a.does((s) => s.logout())
  expect([a.now.logoutFailed, a.who, b.who]).toEqual([false, null, null])
})

it('clears every tab when the account is deleted', async () => {
  const [a, b] = [await openTab(), await openTab()]
  await a.does((s) => s.deleteAccount())
  expect([b.who, b.now.positions, saved]).toEqual([null, null, {}])
})

it('shows the new person in every tab after a sign-in', async () => {
  const b = await openTab()
  cookie = NOAM
  await openTab('/login?login=ok')
  expect([b.who, b.now.positions]).toEqual(['Noam', null])
})

it('checks who is signed in when a tab is looked at again', async () => {
  const a = await openTab()
  cookie = NOAM
  await lookAgain()
  expect([a.who, a.now.positions]).toEqual(['Noam', null])
  cookie = null
  await lookAgain()
  expect(a.who).toBeNull()
})

it('keeps the page when that check has no connection', async () => {
  const a = await openTab()
  broken['GET /api/auth/me'] = 0
  await lookAgain()
  expect([a.who, a.now.positions]).toEqual(['Dana', MINE])
})

it("never changes another person's account from an old tab", async () => {
  for (const change of ['save', 'clear', 'delete'] as const) {
    cookie = DANA
    const a = await openTab()
    cookie = NOAM
    saved[2] = OTHER
    const error = await a.does((s) => (change === 'save' ? s.savePositions(MINE, true) : change === 'clear' ? s.clearPositions() : s.deleteAccount()))
    expect(error, change).toBeInstanceOf(Error)
    expect([saved[2], cookie, a.who], change).toEqual([OTHER, NOAM, 'Noam'])
  }
})

it('updates the other tab when views are saved or deleted', async () => {
  const [a, b] = [await openTab(), await openTab()]
  await a.does((s) => s.savePositions(OTHER, true))
  expect(b.now.positions).toEqual(OTHER)
  const form = b.now.epoch
  await a.does((s) => s.clearPositions())
  expect([b.now.positions, b.now.epoch]).toEqual([null, form + 1])
})

it("forgets the browser's answers when another tab deletes them", async () => {
  cookie = null
  localStorage.setItem('golden_positions', JSON.stringify(MINE))
  const a = await openTab()
  expect(a.now.positions).toEqual(MINE)
  localStorage.removeItem('golden_positions')
  // The browser sends this to the other tabs only.
  window.dispatchEvent(new StorageEvent('storage', { key: 'golden_positions' }))
  await settle()
  expect(a.now.positions).toBeNull()
})
