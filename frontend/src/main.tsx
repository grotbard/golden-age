import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { CatchCrash } from './components/ErrorPage'
import { Router } from './components/Router'
import { ApiError } from './lib/api'
import { SessionProvider } from './lib/session'
import { App } from './App'
import './fonts'
import './index.css'

// Asking again helps a failing server, not a missing page.
const retry = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiError && error.status < 500)

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry, refetchOnWindowFocus: false, staleTime: 5 * 60_000 } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <CatchCrash whole>
      <QueryClientProvider client={queryClient}>
        <Router>
          <SessionProvider>
            <App />
          </SessionProvider>
        </Router>
      </QueryClientProvider>
    </CatchCrash>
  </StrictMode>,
)
