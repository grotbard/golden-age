import type { Positions, Tag } from './types'

/**
 * The open formula behind every personal verdict. It runs in the browser.
 *
 * Each tag contributes direction × position, both on -2..2, so moving toward
 * the user's side adds and moving away subtracts. Contributions are weighted
 * by how much the user cares, then divided by the largest total these tags
 * could have reached. The score is therefore always between -1 and 1.
 *
 * A topic where the user stands in the middle pulls neither way and is left
 * out of the score. So a law is "mixed" only when topics pull in both directions.
 */
/** Every outcome of an analysed law. Together they account for all of them. */
export const OUTCOMES = ['positive', 'negative', 'mixed', 'neutral', 'no_view', 'no_impact', 'not_compared'] as const
export type Outcome = (typeof OUTCOMES)[number]
export type VerdictKind = Outcome | 'not_analyzed'

export interface Contribution {
  tag: Tag
  /** direction × position × importance; the sign says which way it pulls. */
  points: number
}

export interface Verdict {
  kind: VerdictKind
  score: number
  contributions: Contribution[]
}

/** Scores closer to zero than this are reported as mixed. */
export const THRESHOLD = 0.25

export function computeVerdict(law: { analyzed_at: string | null; tags: Tag[]; tag_left_out?: boolean }, positions: Positions): Verdict {
  const empty = { score: 0, contributions: [] }
  if (!law.analyzed_at) return { kind: 'not_analyzed', ...empty }
  // Its only tag was wrong, which doesn't mean that it touches no topic.
  if (law.tags.length === 0) return { kind: law.tag_left_out ? 'not_compared' : 'no_impact', ...empty }

  let total = 0
  let max = 0
  const contributions: Contribution[] = []
  for (const tag of law.tags) {
    const view = positions[tag.axis]
    if (!view || view.importance === 0) continue
    const points = tag.direction * view.position * view.importance
    total += points
    if (points !== 0) max += Math.abs(tag.direction) * 2 * view.importance
    contributions.push({ tag, points })
  }
  if (contributions.length === 0) return { kind: 'no_view', ...empty }
  if (max === 0) return { kind: 'neutral', score: 0, contributions }

  const score = total / max
  const kind = score >= THRESHOLD ? 'positive' : score <= -THRESHOLD ? 'negative' : 'mixed'
  return { kind, score, contributions }
}

/** How many of these laws ended in each outcome. The counts add up to `analysed`. */
export function countOutcomes(verdicts: Verdict[]): { analysed: number; counts: Record<Outcome, number> } {
  const counts = Object.fromEntries(OUTCOMES.map((o) => [o, 0])) as Record<Outcome, number>
  let analysed = 0
  for (const { kind } of verdicts) {
    if (kind === 'not_analyzed') continue
    counts[kind]++
    analysed++
  }
  return { analysed, counts }
}
