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
  /** Earlier laws that this one repealed. */
  repeals: Repealed[]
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
}

/** Israeli calendar days, YYYY-MM-DD. `end` is null while the period runs. */
export interface Period {
  start: string
  end: string | null
}
export interface FactionPeriod extends Period {
  id: number
  /** The Knesset. Each one gives its factions new ids. */
  term: number
  name: string
}

export type VoteResult = 'for' | 'against' | 'abstained' | 'present'
/** Counted from the list sent with them. */
export type VoteTotals = Record<VoteResult | 'recorded', number>

export interface MemberVote {
  id: number
  name: string
  /** null: a member that day, but not recorded in this vote. */
  result: VoteResult | null
  /** The faction they left for this one on the day of the vote. */
  left_faction: string | null
}
export interface FactionVotes {
  id: number | null
  name: string | null
  members: MemberVote[]
}
export interface FinalVote {
  date: string
  method: 'electronic' | 'roll_call' | 'show_of_hands'
  /** null when the vote was not recorded by name. */
  totals: VoteTotals | null
  factions: FactionVotes[]
  replaced: { id: number; name: string }[]
}
export interface LawVote {
  /** null when the feed was never searched for this law's vote. */
  checked_at: string | null
  vote: FinalVote | null
}

export interface LegislatorItem {
  id: number
  first_name: string
  last_name: string
  factions: FactionPeriod[]
}
export interface LawVoteItem {
  law_id: number
  title: string
  date: string
  result: VoteResult | null
}
export interface Legislator extends LegislatorItem {
  service: Period[]
  totals: VoteTotals
  /** Every final vote recorded by name while they served, newest first. */
  votes: LawVoteItem[]
  /** Votes on the day their service began or ended, without a record of them. */
  replaced: LawVoteItem[]
}
