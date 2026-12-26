import type { Query } from '@tanstack/react-query'
import { ApiError } from './api'

const AGAIN_MS = 10_000

/** Asking again helps a failing server, not a missing page. */
const helps = (error: unknown) => !(error instanceof ApiError && error.status < 500)

export const retry = (failures: number, error: Error) => failures < 1 && helps(error)

/** After an error, by itself, until there is an answer. */
export const again = (query: Pick<Query, 'state'>) =>
  query.state.status === 'error' && helps(query.state.error) ? AGAIN_MS : false
