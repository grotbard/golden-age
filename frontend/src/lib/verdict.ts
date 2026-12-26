import type { Law, Positions, Tag } from './types'

/**
 * The open formula behind every personal verdict. It runs in the browser.
 *
 * Each tag contributes direction × position, both on -2..2, so moving toward
 * the user's side adds and moving away subtracts. Contributions are weighted
 * by how much the user cares, then divided by the largest total these tags
 * could have reached. The score is therefore always between -1 and 1.
 */
export type VerdictKind = 'positive' | 'negative' | 'mixed' | 'no_impact' | 'no_view' | 'not_analyzed'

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

export function computeVerdict(law: Pick<Law, 'analyzed_at' | 'tags'>, positions: Positions): Verdict {
  const empty = { score: 0, contributions: [] }
  if (!law.analyzed_at) return { kind: 'not_analyzed', ...empty }
  if (law.tags.length === 0) return { kind: 'no_impact', ...empty }

  let total = 0
  let max = 0
  const contributions: Contribution[] = []
  for (const tag of law.tags) {
    const view = positions[tag.axis]
    if (!view || view.importance === 0) continue
    const points = tag.direction * view.position * view.importance
    total += points
    max += Math.abs(tag.direction) * 2 * view.importance
    contributions.push({ tag, points })
  }
  if (max === 0) return { kind: 'no_view', ...empty }

  const score = total / max
  const kind = score >= THRESHOLD ? 'positive' : score <= -THRESHOLD ? 'negative' : 'mixed'
  return { kind, score, contributions }
}
