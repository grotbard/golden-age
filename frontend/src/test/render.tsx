import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { StaticRouter } from 'react-router'
import { vi } from 'vitest'
import { SessionProvider } from '../lib/session'
import type { Positions } from '../lib/types'

/** A page as one visitor first sees it, with the given answers from the API. */
export function render(page: ReactNode, location: string, positions: Positions | null, answers: [unknown[], unknown][]) {
  vi.stubGlobal('localStorage', { getItem: () => JSON.stringify(positions) })
  const client = new QueryClient()
  for (const [key, data] of answers) client.setQueryData(key, data)
  const html = renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <StaticRouter location={location}><SessionProvider>{page}</SessionProvider></StaticRouter>
    </QueryClientProvider>,
  )
  vi.unstubAllGlobals()
  // The router's own mark on every link, for a feature we don't use.
  return html.replaceAll(' data-discover="true"', '')
}
