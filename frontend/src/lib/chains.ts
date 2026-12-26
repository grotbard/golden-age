import type { Law } from './types'
import { groupOf, israeliToday, voidedBy, type Group } from './validity'

/** "continued": another law of the same chain is counted instead of this one. */
export type ResultGroup = Group | 'continued'

export interface Counted {
  /** Where each analysed law is counted, by its id. */
  groups: Map<number, ResultGroup>
  /** The chains each law is in, by its id. */
  chains: Map<number, number[]>
  /** Laws counted although the last law of their chain isn't analysed. */
  lastNotAnalysed: number
}

/** A new or similar arrangement ("renewed", "replaced") is another law, and counts by itself. */
const SAME = ['extended', 'permanent', 'permanent_changed', 'permanent_identical']

/**
 * Counts an arrangement once, however many laws extended it: by the last analysed
 * law that touches a topic, or else the last analysed one. Uses only the laws,
 * never the visitor's views.
 */
export function countChains(laws: Law[], today = israeliToday()): Counted {
  const byId = new Map(laws.map((law) => [law.id, law]))
  const next = new Map<number, Law>()
  for (const { id, validity: v } of laws) {
    const law = v?.next_id && v.next_step && SAME.includes(v.next_step) ? byId.get(v.next_id) : undefined
    if (law) next.set(id, law)
  }
  const continues = new Set([...next.values()].map((law) => law.id))

  const chains: Counted['chains'] = new Map()
  const counted = new Map<number, Group>()
  const others = new Set<number>()
  const early = new Set<number>()
  // One chain for each first law, so a law that ends two chains is in both.
  laws.filter((law) => next.has(law.id) && !continues.has(law.id)).forEach((first, index) => {
    const chain = [first]
    // Every step goes to a later law, so this ends.
    for (let law = next.get(first.id); law; law = next.get(law.id)) chain.push(law)
    const last = chain[chain.length - 1]
    // Void or repealed in the middle: each law counts by itself.
    if (chain.some((law) => law !== last && (law.repeal || voidedBy(law)))) return
    for (const law of chain) chains.set(law.id, [...(chains.get(law.id) ?? []), index])

    // An earlier law of which only a part was temporary counts by itself: the rest stands on its own.
    const analysed = chain.filter((law) => law.analyzed_at && (law === last || law.validity?.scope === 'whole')).reverse()
    if (analysed.length === 0) return
    const one = analysed.find((law) => law.tags.length > 0) ?? analysed[0]
    counted.set(one.id, last.repeal || voidedBy(last) ? groupOf(last, today) : groupOf(one, today))
    for (const law of analysed) others.add(law.id)
    if (!last.analyzed_at) early.add(one.id)
  })

  const groups: Counted['groups'] = new Map()
  for (const law of laws)
    if (law.analyzed_at) groups.set(law.id, counted.get(law.id) ?? (others.has(law.id) ? 'continued' : groupOf(law, today)))
  return { groups, chains, lastNotAnalysed: early.size }
}
