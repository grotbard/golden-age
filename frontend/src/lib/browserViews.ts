import type { Positions, Profile, User } from './types'

/**
 * The answers kept in this browser. Several people may share a computer, so an
 * account never takes them for its own until its owner says they are.
 */
const KEY = 'golden_positions'
/** The account whose owner said the answers are theirs, or ASKING while the question is open. */
const OWNER = 'golden_positions_owner'
export const ASKING = 'asking'
/** null is what clearing the whole storage reports. */
export const isBrowserKey = (key: string | null) => key === null || key === KEY || key === OWNER

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    /* storage unavailable in a private window */
  }
}

/** Someone chose to go on without an account, so the way to the questionnaire doesn't offer one again. */
const WITHOUT = 'golden_without_account'
// Also here, or a browser without storage would be led back to the choice forever.
let without = false
export const goesWithout = () => without || read(WITHOUT) !== null
export function goWithout(yes: boolean) {
  without = yes
  write(WITHOUT, yes ? '1' : null)
}

export interface BrowserViews {
  positions: Positions | null
  owner: string | null
}
export function readBrowser(): BrowserViews {
  try {
    return { positions: JSON.parse(read(KEY) ?? 'null'), owner: read(OWNER) }
  } catch {
    return { positions: null, owner: null }
  }
}
export function writeBrowser({ positions, owner }: BrowserViews) {
  write(KEY, positions && JSON.stringify(positions))
  write(OWNER, positions && owner)
}

/** 'loading' and 'failed' are about the views saved in the account. */
export type Account = { state: 'loading' | 'failed' } | { state: 'ready'; positions: Positions | null; kept?: Profile | null }

export interface Shown {
  /** The views the site works with. */
  positions: Positions | null
  savedToAccount: boolean
  /** ask: whose are the browser's answers? differ: the account has others, and those are shown. */
  question: 'ask' | 'differ' | null
}

/** Whose views to show, from who is signed in and what the account and the browser hold. */
export function whoseViews(user: User | null, account: Account, browser: BrowserViews): Shown {
  const shown = (positions: Positions | null, savedToAccount = false, question: Shown['question'] = null): Shown =>
    ({ positions, savedToAccount, question })
  if (!user) return shown(account.state === 'loading' && browser.owner === ASKING ? null : browser.positions)
  if (account.state !== 'ready') return shown(null)
  if (account.positions) {
    return shown(account.positions, true, browser.positions && !same(account.positions, browser.positions) ? 'differ' : null)
  }
  if (!browser.positions || browser.owner === String(user.id)) return shown(browser.positions)
  return shown(null, false, 'ask')
}

export function same(a: Positions, b: Positions): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)])
  return [...keys].every((k) => a[k]?.position === b[k]?.position && a[k]?.importance === b[k]?.importance)
}
