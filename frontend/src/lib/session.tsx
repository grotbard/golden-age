import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import { ASKING, readBrowser, whoseViews, writeBrowser, type Account, type BrowserViews, type Shown } from './browserViews'
import { clearListState } from './listState'
import type { Positions, User } from './types'

/**
 * Who is signed in, and their views. Without an account the views live only
 * in this browser; with one, the copy saved on the server is used.
 */
interface Session extends Shown {
  loading: boolean
  user: User | null
  /** null when we couldn't find out. */
  googleEnabled: boolean | null
  /** The views saved in the account couldn't be loaded. */
  accountFailed: boolean
  /** Someone just signed out, and answers that were never saved stayed in the browser. */
  leftBehind: boolean
  /** Changes when the views on the screen may belong to someone else, so no form keeps them. */
  epoch: number
  reload: () => Promise<void>
  savePositions: (positions: Positions, toAccount: boolean) => Promise<void>
  clearPositions: () => Promise<void>
  claimBrowserViews: () => void
  deleteBrowserViews: () => void
  dismissLeftBehind: () => void
  logout: () => Promise<void>
  deleteAccount: () => Promise<void>
}

const Ctx = createContext<Session | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true)
  const [user, setUser] = useState<User | null>(null)
  const [googleEnabled, setGoogleEnabled] = useState<boolean | null>(null)
  const [account, setAccount] = useState<Account>({ state: 'loading' })
  const [browser, setBrowser] = useState<BrowserViews>(readBrowser)
  const [leftBehind, setLeftBehind] = useState(false)
  const [epoch, setEpoch] = useState(0)

  const shown = whoseViews(user, account, browser)

  function keep(next: BrowserViews) {
    writeBrowser(next)
    setBrowser(next)
  }

  async function reload() {
    // Reading who is signed in must not wait for, or fail with, the sign-in settings.
    const config = api.get<{ google_enabled: boolean }>('/api/auth/config')
      .then((c) => setGoogleEnabled(c.google_enabled), () => setGoogleEnabled(null))
    let who: User | null = null
    try {
      who = await api.get<User>('/api/auth/me')
      const profile = await api.get<{ positions: Positions } | null>('/api/profile')
      const loaded: Account = { state: 'ready', positions: profile?.positions ?? null }
      const kept = readBrowser()
      // A reload must not show them for a moment while the question is open.
      if (whoseViews(who, loaded, kept).question === 'ask') keep({ ...kept, owner: ASKING })
      setAccount(loaded)
    } catch (err) {
      // 401 just means "not signed in".
      if (!(err instanceof ApiError && err.status === 401)) console.error(err)
      setAccount({ state: 'failed' })
    }
    setUser(who)
    await config
    setLoading(false)
  }
  useEffect(() => {
    void reload()
  }, [])

  async function savePositions(next: Positions, toAccount: boolean) {
    const mine = !user || browser.owner === String(user.id)
    if (toAccount) {
      await api.put('/api/profile', { positions: next, consent: true })
      setAccount({ state: 'ready', positions: next })
      if (mine) keep({ positions: null, owner: null })
    } else {
      // Without consent no server copy may remain.
      if (user) await api.del('/api/profile')
      setAccount({ state: 'ready', positions: null })
      keep({ positions: next, owner: user && String(user.id) })
    }
  }

  async function clearPositions() {
    if (user) await api.del('/api/profile')
    clearListState()
    setAccount({ state: 'ready', positions: null })
    const mine = !user || browser.owner === String(user.id)
    // Someone else's answers may be here too, and the question about them opens now.
    keep(mine ? { positions: null, owner: null } : { ...browser, owner: ASKING })
  }

  function deleteBrowserViews() {
    clearListState()
    keep({ positions: null, owner: null })
    setLeftBehind(false)
    setEpoch((n) => n + 1)
  }

  /** What signing out and deleting the account share: nothing of the account stays on the screen. */
  function leave(kept: BrowserViews) {
    clearListState()
    keep(kept)
    setUser(null)
    setAccount({ state: 'ready', positions: null })
    setLeftBehind(Boolean(kept.positions))
    setEpoch((n) => n + 1)
  }

  async function logout() {
    await api.post('/api/auth/logout')
    // An open question ends here: without an account they are simply this browser's answers.
    leave({ ...browser, owner: browser.owner === ASKING ? null : browser.owner })
  }

  async function deleteAccount() {
    await api.del('/api/auth/me')
    leave(user && browser.owner === String(user.id) ? { positions: null, owner: null } : { ...browser, owner: null })
  }

  return (
    <Ctx.Provider
      value={{
        ...shown, loading, user, googleEnabled, accountFailed: Boolean(user) && account.state === 'failed', leftBehind, epoch,
        reload, savePositions, clearPositions, deleteBrowserViews, logout, deleteAccount,
        claimBrowserViews: () => user && keep({ ...browser, owner: String(user.id) }),
        dismissLeftBehind: () => setLeftBehind(false),
      }}
    >
      {children}
    </Ctx.Provider>
  )
}

export function useSession(): Session {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useSession must be used inside SessionProvider')
  return ctx
}
