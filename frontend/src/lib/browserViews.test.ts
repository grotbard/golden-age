import { expect, it } from 'vitest'
import { ASKING, whoseViews, type Account } from './browserViews'
import type { Positions } from './types'

const user = { id: 7, email: 'a@example.com', full_name: 'א', picture_url: null }
const mine: Positions = { economy: { position: 2, importance: 1 } }
const other: Positions = { economy: { position: -2, importance: 1 } }
const account = (positions: Positions | null): Account => ({ state: 'ready', positions })
const browser = (positions: Positions | null, owner: string | null = null) => ({ positions, owner })

it('uses the answers of the browser without an account', () => {
  for (const state of ['loading', 'failed'] as const) {
    expect(whoseViews(null, { state }, browser(mine))).toEqual({ positions: mine, savedToAccount: false, question: null })
  }
})

it('asks whose the answers are, and shows none until then', () => {
  for (const owner of [null, ASKING, '8']) {
    expect(whoseViews(user, account(null), browser(mine, owner))).toEqual({ positions: null, savedToAccount: false, question: 'ask' })
  }
  // Also while the page loads again.
  expect(whoseViews(null, { state: 'loading' }, browser(mine, ASKING)).positions).toBeNull()
})

it('uses them after a yes, and still not as saved', () => {
  expect(whoseViews(user, account(null), browser(mine, '7'))).toEqual({ positions: mine, savedToAccount: false, question: null })
})

it("shows the account's views, and says when the browser has others", () => {
  expect(whoseViews(user, account(mine), browser(other, '7'))).toEqual({ positions: mine, savedToAccount: true, question: 'differ' })
  expect(whoseViews(user, account(mine), browser(mine)).question).toBeNull()
  expect(whoseViews(user, account(mine), browser(null)).question).toBeNull()
  // One answer more is a difference too.
  expect(whoseViews(user, account(mine), browser({ ...mine, religion: { position: 0, importance: 1 } })).question).toBe('differ')
})

it("shows nobody's views while the account's are unknown", () => {
  for (const state of ['loading', 'failed'] as const) {
    expect(whoseViews(user, { state }, browser(other, '7'))).toEqual({ positions: null, savedToAccount: false, question: null })
  }
})
