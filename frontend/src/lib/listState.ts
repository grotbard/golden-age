import type { Order, SideFilter } from './score'
import type { Outcome } from './verdict'

/**
 * What the visitor did with the law list. The verdict filter and the place in
 * the list hint at their views, so both stay in this tab's sessionStorage,
 * never in the URL, and go away together with the views.
 */
const PREFIX = 'golden_list_'
const OUTCOME = `${PREFIX}outcome`

function read(key: string): string | null {
  try {
    return sessionStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key: string, value: string) {
  try {
    if (value) sessionStorage.setItem(key, value)
    else sessionStorage.removeItem(key)
  } catch {
    /* storage unavailable: nothing is remembered */
  }
}

export const readOutcome = () => (read(OUTCOME) ?? '') as Outcome | ''
export const writeOutcome = (outcome: Outcome | '') => write(OUTCOME, outcome)

/** Which side someone looks for hints at their views as well. */
export interface ByScore {
  side: SideFilter | ''
  score: string
  order: Order | ''
}
const BY_SCORE = `${PREFIX}by_score`
export function readByScore(): ByScore {
  const none: ByScore = { side: '', score: '', order: '' }
  try {
    return { ...none, ...JSON.parse(read(BY_SCORE) ?? '{}') }
  } catch {
    return none
  }
}
export const writeByScore = (chosen: ByScore) => write(BY_SCORE, chosen.side || chosen.score || chosen.order ? JSON.stringify(chosen) : '')

/** A place belongs to one entry of the browser's history. */
export interface Place {
  scroll: number
  shown?: number
}
export function readPlace(entry: string): Place | null {
  try {
    return JSON.parse(read(`${PREFIX}place_${entry}`) ?? 'null')
  } catch {
    return null
  }
}
export const writePlace = (entry: string, place: Partial<Place>) =>
  write(`${PREFIX}place_${entry}`, JSON.stringify({ scroll: 0, ...readPlace(entry), ...place }))

export function clearListState() {
  try {
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(PREFIX)) sessionStorage.removeItem(key)
  } catch {
    /* nothing was stored */
  }
}
