import { AREAS, LEFT, RIGHT, scoreOf, signed } from './labels'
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
export const SIDE_FILTERS: Record<SideFilter, string> = { right: RIGHT.name, none: NO_DIRECTION, left: LEFT.name }
export const isOnSide = (law: Law, side: SideFilter) => leanOf(law) === side || (leanOf(law) === 'tie' && side !== 'none')

export type Order = 'left' | 'right'
/** Those without one number come last whichever way the scores go, and in this order. */
const UNSCORED: Lean[] = ['tie', 'own_words', 'not_analysed', 'no_summary']
/** Sorted by score. Laws with the same score keep the order they came in. */
export function byScore<T extends { law: Law }>(rows: T[], order: Order): T[] {
  const place = ({ law }: T) => (typeof law.score === 'number' ? (order === 'left' ? law.score : -law.score) : 2 + UNSCORED.indexOf(leanOf(law)))
  return [...rows].sort((a, b) => place(a) - place(b))
}

/** "ימין +0.5", or "0 · לא מצאנו כיוון". Null for a law without one number. */
export function scoreInWords({ score, lean }: Pick<Law, 'score' | 'lean'>): string | null {
  if (typeof score !== 'number') return null
  if (lean === 'none') return `${signed(0)} · ${NO_DIRECTION}`
  return `${(score < 0 ? LEFT : RIGHT).name} ${signed(score)}`
}

/** The heading over laws of one kind, in a list sorted by score. */
export function groupInWords(law: Law): string {
  const lean = leanOf(law)
  return scoreInWords(law) ?? { tie: TIE, own_words: 'גיוס ושירות, בלי ימין או שמאל', not_analysed: NOT_ANALYSED, no_summary: NOTHING_TO_ANALYSE }[lean as 'tie']
}

/** The weaker side of a law, by area: "בתחום „סביבה”: שמאל −0.5". */
export const againstInWords = (law: Pick<Law, 'against' | 'tags'>) =>
  law.tags.filter((tag) => law.against?.includes(tag.axis)).map((tag) => `בתחום „${AREAS[tag.axis]}”: ${(tag.direction < 0 ? LEFT : RIGHT).name} ${signed(scoreOf(tag)!)}`)
