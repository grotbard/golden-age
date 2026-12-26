/**
 * Whether a law sets a Basic Law or amends one, by its official name alone:
 * the name must start with "חוק-יסוד". A name that only mentions one doesn't count,
 * and neither does "חוק יסודות המשפט", where the word goes on.
 */
export type BasicLaw = 'basic' | 'amendment'

/** Marks of writing direction, which nobody sees. */
const MARKS = /[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g
/** Any space or dash, also the Hebrew one. */
const BASIC = /^\s*חוק[\s\p{Pd}\u2212]+יסוד(?![א-ת])/u

export function basicLaw(title: string): BasicLaw | null {
  const name = title.replace(MARKS, '')
  if (!BASIC.test(name)) return null
  return name.includes('תיקון') ? 'amendment' : 'basic'
}
