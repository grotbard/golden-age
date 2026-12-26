// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { SessionProvider } from '../lib/session'
import { LawsPage } from '../pages/LawsPage'
import { LegislatorsPage } from '../pages/LegislatorsPage'
import { Router } from './Router'

it.each([['/laws', <LawsPage />], ['/legislators', <LegislatorsPage />]])('keeps every letter typed in the search at %s', async (path, page) => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', () => new Promise(() => {}))
  window.history.replaceState(null, '', path)
  const root = createRoot(document.body.appendChild(document.createElement('div')))
  await act(async () => root.render(
    <QueryClientProvider client={new QueryClient()}><Router><SessionProvider>{page}</SessionProvider></Router></QueryClientProvider>,
  ))
  const box = document.querySelector<HTMLInputElement>('input[type=search]')!
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
  // All in one go: each letter must already be there when the next one comes.
  await act(async () => {
    for (const letter of 'מס 1') {
      set.call(box, box.value + letter)
      box.dispatchEvent(new Event('input', { bubbles: true }))
      await Promise.resolve()
    }
  })
  expect(box.value).toBe('מס 1')
  expect(new URLSearchParams(window.location.search).get('q')).toBe('מס 1')
  await act(async () => root.unmount())
  vi.unstubAllGlobals()
})
