// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { App } from '../App'
import { Router } from '../components/Router'
import { goWithout } from '../lib/browserViews'
import { SessionProvider } from '../lib/session'
import type { Config, Positions, Profile, User } from '../lib/types'

/** Joining, keeping answers, and the account page, in the whole site. */
const DANA = { id: 1, email: 'dana@example.com', full_name: 'Dana' }
const AXES = [
  { key: 'economy', name: 'כלכלה', statement: 'משפט על כלכלה', statement_sign: 1 },
  { key: 'security', name: 'ביטחון', statement: 'משפט על ביטחון', statement_sign: 1 },
]
const FOR: Positions = { economy: { position: 2, importance: 1 } }
const AGAINST: Positions = { economy: { position: -2, importance: 1 } }
const STATEMENT = 'משפט ההסכמה כפי שהשרת שולח'

let user: User | null
let account: Positions | null | 'unreadable'
let revision: number
let agreed: string
let text: string
let config: Config
let puts: { consent_version: string; revision: string | null }[]
let deletes: string[]
let root: Root

const profile = (): Profile | null => account && {
  positions: account === 'unreadable' ? null : account, revision: String(revision), updated_at: '2026-12-01T10:00:00Z', consent_version: agreed, ask_again: agreed !== text,
}
async function server(url: string, init?: RequestInit) {
  const call = `${init?.method ?? 'GET'} ${url.split('?')[0]}`
  const answer = (status: number, body: unknown = null) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  if (call === 'GET /api/auth/config') return answer(200, config)
  if (call === 'GET /api/axes' || call.endsWith('/axes')) return answer(200, AXES)
  if (call === 'GET /api/profile/consent') return config.storing ? answer(200, { version: text, statement: STATEMENT, notice: ['פרטי השמירה'] }) : answer(503)
  if (/\/api\/(auth\/me|profile)/.test(call)) {
    if (!user) return answer(401, { detail: 'Not authenticated' })
    if (call === 'GET /api/auth/me') return answer(200, user)
    if (call === 'GET /api/profile') return answer(200, profile())
    if (call === 'GET /api/auth/me/everything') return answer(200, {
      ...user, phone: null, joined_at: '2026-11-01T10:00:00Z', signs_in_with_google: true, answers: profile(),
      consents: account ? [{ kind: 'answers', version: agreed, given_at: '2026-11-02T10:00:00Z', withdrawn_at: null }] : [],
    })
    if (call === 'PUT /api/profile') {
      const body = JSON.parse(String(init?.body))
      puts.push(body)
      if (body.consent_version !== text) return answer(409, { detail: { code: 'consent_changed' } })
      if (body.revision !== (profile()?.revision ?? null)) return answer(409, { detail: { code: 'other_answers' } })
      account = body.positions
      agreed = text
      revision++
      return answer(200, profile())
    }
    deletes.push(call)
    account = null
    if (call === 'DELETE /api/auth/me') user = null
    return answer(204)
  }
  // The laws don't matter here.
  return answer(500, {})
}

const settle = () => act(() => new Promise((done) => setTimeout(done, 60)))
async function open(address: string) {
  window.history.replaceState(null, '', address)
  root = createRoot(document.body.appendChild(document.createElement('div')))
  act(() => root.render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Router><SessionProvider><App /></SessionProvider></Router>
    </QueryClientProvider>,
  ))
  await settle()
}
const page = () => document.querySelector('main')!.textContent!
const find = (name: string, within = 'body') =>
  [...document.querySelectorAll<HTMLElement>(`${within} button, ${within} a, ${within} label`)].find((e) => e.textContent!.replace('✓', '').trim() === name)
async function press(name: string) {
  const it = find(name)
  if (!it) throw new Error(`No "${name}" in: ${document.body.textContent}`)
  await act(async () => it.click())
  await settle()
}
const box = () => document.querySelector<HTMLInputElement>('input[aria-describedby="consent-notice"]')
const inBrowser = () => JSON.parse(localStorage.getItem('golden_positions') ?? 'null')

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', server)
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('confirm', () => true)
  vi.spyOn(console, 'error').mockImplementation(() => {})
  const jsdom = (globalThis as unknown as { jsdom: { window: Window } }).jsdom.window
  vi.stubGlobal('localStorage', jsdom.localStorage)
  vi.stubGlobal('sessionStorage', jsdom.sessionStorage)
  localStorage.clear()
  sessionStorage.clear()
  goWithout(false)
  user = DANA
  account = null
  revision = 1
  agreed = text = 'v1'
  config = { google_enabled: true, methods: ['google'], storing: true, notice: ['מה שומרים בחשבון'], joining: 'מה שהלחיצה מאשרת', joining_version: '3-abc', contact: 'contact@example.com', emptied_at: null }
  puts = []
  deletes = []
})
afterEach(() => {
  act(() => root.unmount())
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('offers an account before the questionnaire once, and never insists', async () => {
  user = null
  await open('/views')
  expect(location.pathname).toBe('/login')
  expect(page()).toContain('מה שומרים בחשבון')
  const [before, google] = [find('לפני ההצטרפות: מה נשמר ולמה')!, find('להמשיך עם Google')!]
  expect(before.compareDocumentPosition(google) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(document.getElementById(google.getAttribute('aria-describedby')!)!.textContent).toBe('מה שהלחיצה מאשרת')
  expect(google.getAttribute('href'), 'which text it was').toContain('/api/auth/google/login?agreed=3-abc')
  expect(document.querySelector(before.getAttribute('href')!)!.textContent).toContain('מה שומרים בחשבון')
  for (const line of ['לראות אותן בכל מכשיר', 'רק בדפדפן הזה']) expect(page()).toContain(line)
  await press('להמשיך בלי חשבון')
  expect(location.pathname).toBe('/views')
  expect(page()).toContain('משפט על כלכלה')
  expect(find('אפשר לשמור אותן גם בחשבון'), 'one quiet line').toBeTruthy()
  act(() => root.unmount())
  await open('/views')
  expect(location.pathname).toBe('/views')
})

it('goes on without an account also where the browser keeps nothing', async () => {
  user = null
  const blocked = { getItem: () => { throw new Error() }, setItem: () => { throw new Error() }, removeItem: () => { throw new Error() } }
  vi.stubGlobal('localStorage', blocked)
  vi.stubGlobal('sessionStorage', blocked)
  await open('/views')
  await press('להמשיך בלי חשבון')
  await press('העמדות שלי')
  expect(page()).toContain('משפט על כלכלה')
})

it.each(['answers in the browser', 'joining closed'])('leads straight to the questionnaire with %s', async (why) => {
  user = null
  if (why === 'joining closed') config = { ...config, google_enabled: false, methods: [], storing: false }
  else localStorage.setItem('golden_positions', JSON.stringify(FOR))
  await open('/views')
  expect(location.pathname).toBe('/views')
  expect(Boolean(find('אפשר לשמור אותן גם בחשבון'))).toBe(why !== 'joining closed')
})

it('says when joining is closed, and that every account was removed', async () => {
  user = null
  config = { google_enabled: false, methods: [], storing: false, notice: [], joining: null, joining_version: null, contact: null, emptied_at: '2026-12-20T10:00:00Z' }
  await open('/login')
  expect(page()).toContain('ההצטרפות עוד לא פתוחה')
  expect(page()).not.toContain('בכל מכשיר')
  expect(page()).toContain('מחקנו את כל החשבונות')
  expect(document.querySelector('a[href*="google"]')).toBeNull()
})

it("keeps the answers in the account only after the box is ticked, with the server's text", async () => {
  await open('/views')
  await press('מאוד בעד')
  expect(page()).toContain(STATEMENT)
  expect(page()).toContain('פרטי השמירה')
  expect(box()!.checked).toBe(false)
  await press('שמירה והצגת התוצאות')
  expect([puts, inBrowser()]).toEqual([[], FOR])

  act(() => root.unmount())
  document.body.innerHTML = ''
  await open('/views')
  await act(async () => box()!.click())
  await press('שמירה והצגת התוצאות')
  expect(puts).toMatchObject([{ consent_version: 'v1', revision: null }])
  expect([account, inBrowser()]).toEqual([FOR, null])
})

it('never takes a new text for one they agreed to', async () => {
  account = FOR
  await open('/views')
  expect(box()).toBeNull()
  text = 'v2'
  await press('מאוד נגד')
  await press('שמירה והצגת התוצאות')
  expect([puts.at(-1)!.consent_version, account]).toEqual(['v1', FOR])
  expect(page()).toContain('התשובות עוד לא נשמרו')
  expect(box()!.checked).toBe(false)
  await act(async () => box()!.click())
  await press('שמירה והצגת התוצאות')
  expect([puts.at(-1)!.consent_version, account]).toEqual(['v2', AGAINST])
})

it('asks again when the text changed since', async () => {
  account = FOR
  text = 'v2'
  await open('/views')
  expect(page()).toContain('פרטי השמירה השתנו')
  expect(box()!.checked).toBe(false)
})

it.each(['here', 'account'])('asks which answers to keep when another device saved others: %s', async (which) => {
  account = FOR
  await open('/views')
  account = { security: { position: 1, importance: 2 } }
  revision = 9
  await press('מאוד נגד')
  await press('שמירה והצגת התוצאות')
  expect(page()).toContain('כאן: מאוד נגד')
  expect(page()).toContain('בחשבון: די בעד, חשוב במיוחד')
  expect(account).toEqual({ security: { position: 1, importance: 2 } })
  await press(which === 'here' ? 'את אלה שכאן' : 'את אלה שבחשבון')
  expect(account).toEqual(which === 'here' ? AGAINST : { security: { position: 1, importance: 2 } })
  if (which === 'account') expect(page()).not.toContain('כאן:')
})

it("shows nothing of the account's other answers to someone whose session ended", async () => {
  account = FOR
  await open('/views')
  account = { security: { position: 1, importance: 2 } }
  user = null
  await press('שמירה והצגת התוצאות')
  expect(document.body.textContent).not.toContain('בחשבון: די בעד')
  expect(document.body.textContent).not.toContain('Dana')
})

it('never deletes what the account holds because saving is off', async () => {
  account = FOR
  config = { ...config, storing: false }
  await open('/views')
  expect(page()).toContain('כרגע אי אפשר לשמור שינויים בחשבון')
  expect((find('שמירה והצגת התוצאות') as HTMLButtonElement).disabled).toBe(true)
  expect(deletes).toEqual([])
})

it("offers to answer again when the saved answers can't be read", async () => {
  account = 'unreadable'
  await open('/views')
  expect(page()).toContain('אי אפשר לקרוא יותר')
  await press('מאוד בעד')
  await act(async () => box()!.click())
  await press('שמירה והצגת התוצאות')
  expect(account).toEqual(FOR)
})

it('shows everything that is kept, and withdraws the consent', async () => {
  account = FOR
  await open('/account')
  for (const part of ['Dana', 'dana@example.com', 'המספר הפנימי שלך ב־Google', 'משפט על כלכלה', 'מאוד בעד', 'ניתנה ב־']) expect(page()).toContain(part)
  await press('ביטול ההסכמה ומחיקת התשובות')
  expect([deletes, account, inBrowser()]).toEqual([['DELETE /api/profile'], null, FOR])
  expect(page()).toContain('ההסכמה בוטלה')
})

it("doesn't replace other answers in the browser without asking", async () => {
  account = FOR
  localStorage.setItem('golden_positions', JSON.stringify(AGAINST))
  vi.stubGlobal('confirm', () => false)
  await open('/account')
  await press('ביטול ההסכמה ומחיקת התשובות')
  expect([deletes, account, inBrowser()]).toEqual([[], FOR, AGAINST])
})

it('deletes the account, and then shows nothing of it', async () => {
  account = FOR
  await open('/account')
  await press('מחיקת החשבון')
  expect([deletes, location.pathname]).toEqual([['DELETE /api/auth/me'], '/'])
  expect(document.body.textContent).not.toContain('Dana')
})

it('leads whoever is not signed in from the account page to joining', async () => {
  user = null
  await open('/account')
  expect(location.pathname).toBe('/login')
})

it("shows the server's own texts on the privacy page, linked from every page", async () => {
  user = null
  await open('/method')
  await press('מדיניות הפרטיות')
  expect(location.pathname).toBe('/privacy')
  for (const part of ['מה שומרים בחשבון', STATEMENT, 'פרטי השמירה', 'כתובת הרשת']) expect(page()).toContain(part)
  expect(page()).not.toContain('אי אפשר להצטרף')
  expect(page()).toContain('גם בלי חשבון: contact@example.com')
})

it('says on the privacy page what holds while joining is closed', async () => {
  user = null
  config = { google_enabled: false, methods: [], storing: false, notice: [], joining: null, joining_version: null, contact: null, emptied_at: null }
  await open('/privacy')
  expect(page()).toContain('כרגע אי אפשר להצטרף')
  expect(page()).toContain('עודכן ב־')
  expect(page()).not.toContain('אפשר לפנות אלינו')
  expect(page()).toContain('אפשר לפנות גם לרשות להגנת הפרטיות.')
  expect(page()).toContain('לכל היותר 14 ימים')
  expect(page()).not.toContain('התשובות בחשבון')
})

it('says on the privacy page when joining is open but answers are not kept', async () => {
  user = null
  config = { ...config, storing: false }
  await open('/privacy')
  expect(page()).toContain('מה שומרים בחשבון')
  expect(page()).toContain('כרגע אי אפשר לשמור תשובות בחשבון')
  expect(page()).not.toContain(STATEMENT)
})
