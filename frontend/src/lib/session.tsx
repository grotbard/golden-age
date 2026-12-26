import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import { clearListState } from './listState'
import type { Positions, User } from './types'

/**
 * Who is signed in, and their views. Without an account the views live only
 * in this browser; with one, the copy saved on the server is used.
 */
interface Session {
  loading: boolean
  user: User | null
  googleEnabled: boolean
  positions: Positions | null
  savedToAccount: boolean
  savePositions: (positions: Positions, toAccount: boolean) => Promise<void>
  clearPositions: () => Promise<void>
  logout: () => Promise<void>
  deleteAccount: () => Promise<void>
}

const KEY = 'golden_positions'
const Ctx = createContext<Session | null>(null)

function readLocal(): Positions | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? 'null')
  } catch {
    return null
  }
}

function writeLocal(positions: Positions | null) {
  try {
    if (positions) localStorage.setItem(KEY, JSON.stringify(positions))
    else localStorage.removeItem(KEY)
  } catch {
    /* storage unavailable in a private window */
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true)
  const [user, setUser] = useState<User | null>(null)
  const [googleEnabled, setGoogleEnabled] = useState(false)
  const [positions, setPositions] = useState<Positions | null>(readLocal)
  const [savedToAccount, setSaved] = useState(false)

  useEffect(() => {
    void (async () => {
      try {
        setGoogleEnabled((await api.get<{ google_enabled: boolean }>('/api/auth/config')).google_enabled)
        setUser(await api.get<User>('/api/auth/me'))
        const profile = await api.get<{ positions: Positions } | null>('/api/profile')
        if (profile) {
          setPositions(profile.positions)
          setSaved(true)
        }
      } catch (err) {
        // 401 just means "not signed in".
        if (!(err instanceof ApiError && err.status === 401)) console.error(err)
      } finally {
        setLoading(false)
      }
    })()
  }, [])

  async function savePositions(next: Positions, toAccount: boolean) {
    if (toAccount) {
      await api.put('/api/profile', { positions: next, consent: true })
      writeLocal(null)
    } else {
      // Without consent no server copy may remain, even one we failed to load.
      if (user) await api.del('/api/profile')
      writeLocal(next)
    }
    setPositions(next)
    setSaved(toAccount)
  }

  async function clearPositions() {
    if (user) await api.del('/api/profile')
    forget()
  }

  function forget() {
    writeLocal(null)
    clearListState()
    setPositions(null)
    setSaved(false)
  }

  async function logout() {
    await api.post('/api/auth/logout')
    clearListState()
    if (savedToAccount) forget()
    setUser(null)
  }

  async function deleteAccount() {
    await api.del('/api/auth/me')
    forget()
    setUser(null)
  }

  return (
    <Ctx.Provider
      value={{ loading, user, googleEnabled, positions, savedToAccount, savePositions, clearPositions, logout, deleteAccount }}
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
