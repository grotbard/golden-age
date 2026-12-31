import { CLEARLY, LEFT, LIMITED, RIGHT } from './labels'
import type { Law, Lean } from './types'

/** The five scores a law can have. Nothing lies between them. */
export const SCORES = [-1, -0.5, 0, 0.5, 1] as const
export const TIE = `גם ${RIGHT.name} וגם ${LEFT.name}`
export const NO_DIRECTION = 'לא מצאנו כיוון'
export const NOT_ANALYSED = 'עוד לא נותח'
export const NOTHING_TO_ANALYSE = 'אין תקציר רשמי לנתח'

/** Left out by the server: no official summary, as with most laws. */
export const leanOf = (law: Pick<Law, 'lean'>): Lean => law.lean ?? 'no_summary'

/** What the visitor can filter by. A tie is found under both sides. */
export type SideFilter = 'left' | 'right' | 'none'
/** In the order of the buttons, which starts on the right: the arrow to the right is there too. */
export const SIDE_MARKS: Record<SideFilter, number> = { right: 1, none: 0, left: -1 }
export const isOnSide = (law: Law, side: SideFilter) => leanOf(law) === side || (leanOf(law) === 'tie' && side !== 'none')

export type Order = 'left' | 'right'
/** Those without one number come last whichever way the scores go, and in this order. */
const UNSCORED: Lean[] = ['tie', 'own_words', 'not_analysed', 'no_summary']
/** Sorted by score. Laws with the same score keep the order they came in. */
export function byScore<T extends { law: Law }>(rows: T[], order: Order): T[] {
  const place = ({ law }: T) => (typeof law.score === 'number' ? (order === 'left' ? law.score : -law.score) : 2 + UNSCORED.indexOf(leanOf(law)))
  return [...rows].sort((a, b) => place(a) - place(b))
}

/** What an arrow can show: one of the scores, or both sides alike. */
export type Mark = number | 'tie'
/** Null for a law without an arrow: not analysed, or only about conscription. */
export const markOf = (law: Pick<Law, 'score' | 'lean'>): Mark | null => (leanOf(law) === 'tie' ? 'tie' : law.score ?? null)

const FULL = 24
const DOT = 6
/** In pixels. The one place that says how long an arrow is: as its score. */
export const arrowLength = (mark: Mark) => (mark === 'tie' ? FULL : mark === 0 ? DOT : FULL * Math.abs(mark))

/** The name of an arrow, which only screen readers say: "ימין, 0.5". */
export const markInWords = (mark: Mark) =>
  mark === 'tie' ? TIE : mark === 0 ? NO_DIRECTION : `${(mark < 0 ? LEFT : RIGHT).name}, ${Math.abs(mark)}`

/** The heading over some laws of a list. The key is its name for screen readers. */
export interface Heading {
  key: string
  mark?: Mark
  text?: string
}
/** For a list sorted by the arrow: the arrow itself, and what its length says. */
export function headingOf(law: Law): Heading {
  const mark = markOf(law)
  if (mark !== null) {
    const text = mark === 'tie' ? 'לשני הצדדים' : mark === 0 ? NO_DIRECTION : Math.abs(mark) === 1 ? CLEARLY : LIMITED
    return { key: markInWords(mark), mark, text }
  }
  const text = { own_words: 'גיוס ושירות, בלי חץ', not_analysed: NOT_ANALYSED, no_summary: NOTHING_TO_ANALYSE }[leanOf(law) as 'own_words']
  return { key: text, text }
}
