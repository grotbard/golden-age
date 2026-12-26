export interface User {
  id: number
  email: string
  full_name: string
  picture_url: string | null
}

export interface Axis {
  key: string
  name: string
  negative_pole: string
  positive_pole: string
  statement: string
  statement_sign: 1 | -1
}

/** position: -2..2 along the axis. importance: 0..2, 0 = ignore this topic. */
export interface Position {
  position: number
  importance: number
}
export type Positions = Record<string, Position>

/** What a verdict needs. The evidence comes with the law itself. */
export interface Tag {
  axis: string
  direction: number
}

export interface TagDetail extends Tag {
  explanation: string
  quote: string
}

export interface LawRef {
  id: number
  title: string
  published_at: string | null
}

/** "ai" until a person has confirmed the repeal. */
export type RepealBasis = 'ai' | 'person'
interface RepealBase {
  /** An Israeli calendar day, YYYY-MM-DD. It can be before the repeal was published. */
  effective_on: string
  basis: RepealBasis
}
export interface Repeal extends RepealBase {
  source_url: string
  repealing: LawRef
}
export interface Repealed extends RepealBase {
  decision: LawRef
}

export interface Law {
  id: number
  title: string
  term: number | null
  committee: string | null
  published_at: string | null
  analyzed_at: string | null
  tags: Tag[]
  /** Set when a later law repealed this one. */
  repeal: Repeal | null
}

/** Ours, or the start of the Knesset's; a law with neither has no entry. */
export type Summaries = Record<string, { plain?: string; official?: string }>

export interface LawDetail extends Law {
  tags: TagDetail[]
  plain_summary: string | null
  initiative: string | null
  official_summary: string | null
  source_url: string
  documents: { title: string; format: string; url: string }[]
  analysis_model: string | null
  analysis_partial: boolean
  /** Earlier laws that this one repealed. */
  repeals: Repealed[]
}
