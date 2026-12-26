// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { SessionProvider } from '../lib/session'
import { Layout } from './Layout'

vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
afterEach(() => { document.body.innerHTML = '' })

it.each([[true, true], [false, false]])('offers to sign in only where the server can (%s)', async (google_enabled, offered) => {
  vi.stubGlobal('fetch', async (url: string) =>
    String(url).endsWith('/api/auth/config') ? Response.json({ google_enabled }) : Response.json({ detail: 'Not authenticated' }, { status: 401 }))
  const root = createRoot(document.body.appendChild(document.createElement('div')))
  await act(async () => {
    root.render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter><SessionProvider><Layout /></SessionProvider></MemoryRouter>
      </QueryClientProvider>)
    await new Promise((done) => setTimeout(done, 30))
  })
  expect(Boolean(document.querySelector('header a[href="/login"]'))).toBe(offered)
  await act(async () => root.unmount())
})
