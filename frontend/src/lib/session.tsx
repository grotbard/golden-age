import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import { ASKING, isBrowserKey, readBrowser, same, whoseViews, writeBrowser, type Account, type BrowserViews, type Shown } from './browserViews'
import { clearListState } from './listState'
import { onOtherTab, tellOtherTabs } from './tabs'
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
  /** The server didn't confirm the sign-out, so the account is still open here. */
  logoutFailed: boolean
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
  const [logoutFailed, setLogoutFailed] = useState(false)
  const [epoch, setEpoch] = useState(0)

  // Google has just sent someone back to this tab, so the others may show another person.
  // Read now, because the sign-in page then takes it off the address.
  const [signedIn] = useState(() => typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('login') === 'ok')

  const shown = whoseViews(user, account, browser)

  function keep(next: BrowserViews) {
    writeBrowser(next)
    setBrowser(next)
  }

  // What is on the screen now, for answers that arrive later than it changed.
  const now = useRef({ user, account })
  now.current = { user, account }
  /** Only the last check counts: an older answer could bring back someone who signed out. */
  const check = useRef(0)

  function show(who: User | null, loaded: Account) {
    const before = now.current
    const had = before.account.state === 'ready' && before.account.positions
    const has = loaded.state === 'ready' && loaded.positions
    // Another person, or views that changed in another tab: no form may keep the old ones.
    if (before.user && (before.user.id !== who?.id || !same(had || {}, has || {}))) {
      clearListState()
      setEpoch((n) => n + 1)
    }
    if (who) setLeftBehind(false)
    if (before.user?.id !== who?.id) setLogoutFailed(false)
    const kept = readBrowser()
    // A reload must not show them for a moment while the question is open.
    if (whoseViews(who, loaded, kept).question === 'ask') keep({ ...kept, owner: ASKING })
    else setBrowser(kept)
    setAccount(loaded)
    setUser(who)
  }

  /** Asks the server who is signed in. `again` is for a page that already shows an answer. */
  async function whoIsHere(again: boolean) {
    const mine = ++check.current
    let who: User | null = null
    let loaded: Account = { state: 'failed' }
    try {
      who = await api.get<User>('/api/auth/me')
      const profile = await api.get<{ positions: Positions } | null>('/api/profile')
      loaded = { state: 'ready', positions: profile?.positions ?? null }
    } catch (err) {
      const signedOut = err instanceof ApiError && err.status === 401
      if (signedOut) who = null
      else console.error(err)
      // Without a connection, what is shown stays, unless it belongs to someone else.
      if (again && !signedOut && (!who || who.id === now.current.user?.id)) return
    }
    if (mine === check.current) show(who, loaded)
  }

  async function reload() {
    await Promise.all([
      api.get<{ google_enabled: boolean }>('/api/auth/config').then((c) => setGoogleEnabled(c.google_enabled), () => setGoogleEnabled(null)),
      whoIsHere(false),
    ])
    setLoading(false)
  }

  useEffect(() => {
    void reload().then(() => signedIn && tellOtherTabs('changed'))

    const again = () => void whoIsHere(true)
    const onShown = () => document.visibilityState === 'visible' && again()
    const onStorage = (e: StorageEvent) => {
      if (!isBrowserKey(e.key)) return
      const kept = readBrowser()
      setBrowser(kept)
      // Deleted in another tab, so also from the form in this one.
      if (!kept.positions) {
        clearListState()
        setLeftBehind(false)
        setEpoch((n) => n + 1)
      }
    }
    const stop = onOtherTab((news) => {
      // Signing out clears the screen at once, without waiting for the server.
      if (news === 'left') leave(readBrowser())
      again()
    })
    document.addEventListener('visibilitychange', onShown)
    window.addEventListener('pageshow', onShown)
    window.addEventListener('storage', onStorage)
    return () => {
      stop()
      document.removeEventListener('visibilitychange', onShown)
      window.removeEventListener('pageshow', onShown)
      window.removeEventListener('storage', onStorage)
    }
  }, [])

  /** Before changing an account: a tab that missed the news must not write into someone else's. */
  async function stillMine() {
    if (!user) return
    const who = await api.get<User>('/api/auth/me')
    if (who.id === user.id) return
    await whoIsHere(true)
    throw new Error('Another person is signed in')
  }

  async function savePositions(next: Positions, toAccount: boolean) {
    await stillMine()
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
    if (user) tellOtherTabs('changed')
  }

  async function clearPositions() {
    await stillMine()
    if (user) await api.del('/api/profile')
    clearListState()
    setAccount({ state: 'ready', positions: null })
    const mine = !user || browser.owner === String(user.id)
    // Someone else's answers may be here too, and the question about them opens now.
    keep(mine ? { positions: null, owner: null } : { ...browser, owner: ASKING })
    if (user) tellOtherTabs('changed')
  }

  function deleteBrowserViews() {
    clearListState()
    keep({ positions: null, owner: null })
    setLeftBehind(false)
    setEpoch((n) => n + 1)
  }

  /** What signing out and deleting the account share: nothing of the account stays on the screen. */
  function leave(kept: BrowserViews) {
    check.current += 1
    clearListState()
    setLogoutFailed(false)
    keep(kept)
    setUser(null)
    setAccount({ state: 'ready', positions: null })
    setLeftBehind(Boolean(kept.positions))
    setEpoch((n) => n + 1)
  }

  async function logout() {
    try {
      await api.post('/api/auth/logout')
    } catch (err) {
      console.error(err)
      setLogoutFailed(true)
      return
    }
    // An open question ends here: without an account they are simply this browser's answers.
    leave({ ...browser, owner: browser.owner === ASKING ? null : browser.owner })
    tellOtherTabs('left')
  }

  async function deleteAccount() {
    await stillMine()
    await api.del('/api/auth/me')
    leave(user && browser.owner === String(user.id) ? { positions: null, owner: null } : { ...browser, owner: null })
    tellOtherTabs('left')
  }

  return (
    <Ctx.Provider
      value={{
        ...shown, loading, user, googleEnabled, accountFailed: Boolean(user) && account.state === 'failed', leftBehind, logoutFailed, epoch,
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
