import type { FactionPeriod, VoteResult } from './types'

export const SEATS = 120
export const RESULTS: VoteResult[] = ['for', 'against', 'abstained', 'present']
/** Said about one member or many, so none of them takes a gender or number. */
export const RESULT_NAME: Record<VoteResult, string> = {
  for: 'בעד',
  against: 'נגד',
  abstained: 'הימנעות',
  present: 'נוכחות בלי הצבעה',
}
export const NOT_RECORDED = 'ללא רישום בהצבעה'

/** Next to every count of people who were not recorded. */
export const WHY_NOT_RECORDED =
  '„ללא רישום” לא אומר התנגדות או היעדרות. הרישום לא מציין סיבה, ויש גם הסכמי קיזוז, שבהם חברי כנסת משני הצדדים מסכימים לא להצביע.'

/** The party of today, or the last one, comes first. Periods come in order of time. */
export function partiesOf(factions: FactionPeriod[]) {
  const latestFirst = [...factions].reverse()
  return [...new Set(latestFirst.map((f) => f.party))].map((name) => ({ name, periods: latestFirst.filter((f) => f.party === name) }))
}

/** "הכנסת ה־8", or "הכנסות 3, 8 עד 13". */
export function knessetsOf(terms: number[]) {
  const runs: number[][] = []
  for (const term of [...terms].sort((a, b) => a - b)) {
    const run = runs.at(-1)
    if (run?.at(-1) === term - 1) run.push(term)
    else runs.push([term])
  }
  return terms.length === 1 ? `הכנסת ה־${terms[0]}` : `הכנסות ${runs.map((run) => (run.length > 2 ? `${run[0]} עד ${run.at(-1)}` : run.join(', '))).join(', ')}`
}
