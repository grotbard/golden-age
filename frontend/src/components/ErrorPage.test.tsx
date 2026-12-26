// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { App } from '../App'
import { SessionProvider } from '../lib/session'
import { CatchCrash } from './ErrorPage'
import { Router } from './Router'

const broken = vi.hoisted(() => ({ page: false, header: false }))
vi.mock('../pages/LawPage', () => ({
  LawPage: () => {
    if (broken.page) throw new Error('secret detail')
    return <h1>חוק</h1>
  },
}))
vi.mock('./SignInLink', () => ({
  SignInLink: () => {
    if (broken.header) throw new Error('secret detail')
    return null
  },
}))

let root: Root
const text = () => document.body.textContent!
const wait = () => act(() => new Promise((done) => setTimeout(done, 30)))
async function open(address: string) {
  window.history.pushState(null, '', address)
  root = createRoot(document.body.appendChild(document.createElement('div')))
  await act(async () => root.render(
    <CatchCrash whole><QueryClientProvider client={new QueryClient()}><Router><SessionProvider><App /></SessionProvider></Router></QueryClientProvider></CatchCrash>,
  ))
  await wait()
}
async function follow(name: string) {
  const link = [...document.querySelectorAll('nav a')].find((a) => a.textContent === name) as HTMLElement
  await act(async () => link.click())
  await wait()
}
async function back() {
  window.history.back()
  await wait()
}

beforeEach(() => {
  Object.assign(broken, { page: false, header: false })
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
  vi.stubGlobal('scrollTo', () => {})
  vi.spyOn(console, 'error').mockImplementation(() => {})
})
afterEach(async () => {
  await act(async () => root.unmount())
  document.body.innerHTML = ''
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('keeps the header when a page crashes, and other pages work after it', async () => {
  await open('/method')
  expect(text()).not.toContain('משהו השתבש')

  broken.page = true
  await act(async () => { window.history.pushState(null, '', '/laws/1'); window.dispatchEvent(new PopStateEvent('popstate')) })
  await wait()
  expect(document.querySelector('main')!.textContent).toBe('משהו השתבשיש תקלה אצלנו, והדף הזה לא נפתח. אפשר לטעון אותו מחדש או לעבור לדף אחר.טעינה מחדשלכל החוקים')
  expect(document.querySelector('main a')!.getAttribute('href')).toBe('/laws')
  expect(document.querySelectorAll('header nav a')).toHaveLength(5)
  expect(document.title).toBe('משהו השתבש | תור הזהב')
  expect(text()).not.toContain('secret')

  await back()
  expect(window.location.pathname).toBe('/method')
  expect(document.querySelector('h1')!.textContent).toBe('איך זה עובד')

  await act(async () => window.history.forward())
  await wait()
  expect(text()).toContain('משהו השתבש')
  await follow('איך זה עובד')
  expect(document.querySelector('h1')!.textContent).toBe('איך זה עובד')

  // The same page gets a new chance too.
  broken.page = false
  await back()
  expect(document.querySelector('h1')!.textContent).toBe('חוק')
})

it('shows the message alone when the header crashes', async () => {
  broken.header = true
  await open('/method')
  expect(text()).toContain('משהו השתבש')
  expect(document.querySelector('header')).toBeNull()
  expect(text()).not.toContain('secret')
})
