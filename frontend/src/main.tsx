import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { CatchCrash } from './components/ErrorPage'
import { Router } from './components/Router'
import { again, retry } from './lib/retry'
import { SessionProvider } from './lib/session'
import { App } from './App'
import './fonts'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry, refetchInterval: again, refetchOnWindowFocus: false, staleTime: 5 * 60_000 } },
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
