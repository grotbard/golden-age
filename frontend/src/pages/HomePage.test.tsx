import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { StaticRouter } from 'react-router-dom/server'
import { afterEach, expect, it, vi } from 'vitest'
import { SessionProvider } from '../lib/session'
import type { Law, Positions } from '../lib/types'
import { HomePage } from './HomePage'

afterEach(() => vi.unstubAllGlobals())

const law = (analyzed_at: string | null): Law => ({
  id: 1, title: 'חוק לדוגמה', committee: null, published_at: null, analyzed_at, tags: [{ axis: 'economy', direction: 1 }],
})

/** The home page as one visitor sees it. `laws` is undefined while loading. */
function home(positions: Positions | null, laws?: Law[]) {
  vi.stubGlobal('localStorage', { getItem: () => JSON.stringify(positions) })
  const client = new QueryClient()
  client.setQueryData(['axes'], [])
  client.setQueryData(['summaries'], {})
  client.setQueryData(['example'], null)
  if (laws) client.setQueryData(['laws'], laws)
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <StaticRouter location="/">
        <SessionProvider><HomePage /></SessionProvider>
      </StaticRouter>
    </QueryClientProvider>,
  )
}
const VIEWS = { economy: { position: 2, importance: 1 } }
const INVITE = 'לשאלון: עשר שאלות'
const NOTHING = 'עוד לא ניתחנו אף חוק'

it('invites a visitor who has not answered', () => {
  expect(home(null, [law(null)])).toContain(INVITE)
})

it('confirms saved answers when no law is analysed, instead of asking again', () => {
  const page = home(VIEWS, [law(null)])
  expect(page).toContain('העמדות שלך נשמרו')
  expect(page).toContain(NOTHING)
  expect(page).toContain('href="/laws"')
  expect(page).toContain('href="/views"')
  expect(page).not.toContain(INVITE)
})

it('does not claim nothing is analysed before the laws have loaded', () => {
  const page = home(VIEWS)
  expect(page).not.toContain(NOTHING)
  expect(page).not.toContain(INVITE)
})

it('shows the result once a law is analysed', () => {
  expect(home(VIEWS, [law('2026-01-01')])).toContain('מול העמדות שלך')
})
