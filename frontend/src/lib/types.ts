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

export interface Tag {
  axis: string
  direction: number
  explanation: string
  quote: string
}

export interface Law {
  id: number
  title: string
  plain_summary: string | null
  committee: string | null
  initiative: string | null
  published_at: string | null
  analyzed_at: string | null
  tags: Tag[]
}

export interface LawDetail extends Law {
  official_summary: string | null
  source_url: string
  documents: { title: string; format: string; url: string }[]
  analysis_model: string | null
}
