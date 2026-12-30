import type { OurTopic, Topic } from './labels'
export interface User {
  id: number
  email: string | null
  full_name: string
}

/** What the server has for joining and for keeping answers. */
export interface Config {
  google_enabled: boolean
  methods: 'google'[]
  storing: boolean
  /** What to read before joining. */
  notice: string[]
  /** What a click on Google's button agrees to. */
  joining: string | null
  joining_version: string | null
  /** How to write to whoever runs the site. */
  contact: string | null
  /** Every account was removed then. */
  emptied_at: string | null
}
/** What the account holds. Null positions: they can't be read any more. */
export interface Profile {
  positions: Positions | null
  revision: string
  updated_at: string
  /** The text its owner agreed to. */
  consent_version: string | null
  ask_again: boolean
}
export interface ConsentText {
  version: string
  statement: string
  notice: string[]
}
export interface Everything {
  email: string | null
  full_name: string
  phone: string | null
  joined_at: string
  signs_in_with_google: boolean
  answers: Profile | null
  consents: { kind: 'answers' | 'joining'; version: string; given_at: string; withdrawn_at: string | null }[]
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

/** "ai" until a person has confirmed it. */
/** 'ai_checked': AI compared it with other sources too, and no person confirmed it. */
export type Basis = 'ai' | 'ai_checked' | 'person'
interface RepealBase {
  /** An Israeli calendar day, YYYY-MM-DD. It can be before the repeal was published. */
  effective_on: string
  basis: Basis
}
export interface Repeal extends RepealBase {
  source_url: string
  /** The repealed law had not come into force yet. */
  before_start?: boolean
  repealing: LawRef
}
export interface Repealed extends RepealBase {
  decision: LawRef
}

/** What the High Court ruled on a law. */
export interface Ruling {
  case_number: string
  ruled_on: string
  /** Only "void" is all of the law. */
  effect: 'void' | 'partly_void' | 'postponed' | 'frozen'
  source_url: string
  basis: Basis
}

/** What a later law did with a temporary one, other than extend it. */
export type Outcome = 'permanent' | 'permanent_changed' | 'permanent_identical' | 'renewed' | 'replaced'

/** Until when a law was set. Days are Israeli, YYYY-MM-DD, and the last one is included. */
export interface Validity {
  scope: 'whole' | 'part'
  /** null: no date is stated, only that it is temporary. */
  valid_until: string | null
  /** It can end before that date. */
  at_latest: boolean
  /** Which text says so, and where the published law is if that is the one. */
  source: 'summary' | 'title' | 'law'
  law_url: string | null
  /** The words it is from are gone from the summary, and nobody has read the new one. */
  summary_changed: boolean
  basis: Basis
  /** The last known extension. Its date is null when its summary states none. */
  extended_by: LawRef | null
  extended_until: string | null
  /** The last step: the law that made it permanent or replaced it, and the new end, if stated. */
  followed_by: LawRef | null
  outcome: Outcome | null
  followed_until: string | null
  /** The new arrangement can end before that date. */
  followed_at_latest: boolean
  /** The very next law and what it did, even if it was repealed. Used to count a chain once. */
  next_id: number | null
  next_step: Outcome | 'extended' | null
}

export interface ValidityDetail extends Validity {
  /** The words that say so, or null when only the title does. */
  quote: string | null
  /** The end the summary states, when it isn't the published law's. */
  summary_until: string | null
}

/** The side of a law, or why it has none. The server works it out. */
export type Lean = 'left' | 'right' | 'tie' | 'none' | 'own_words' | 'not_analysed' | 'no_summary'

export interface Law {
  id: number
  title: string
  term: number | null
  committee: string | null
  published_at: string | null
  analyzed_at: string | null
  tags: Tag[]
  /** Left out when there is no official summary. See leanOf. */
  lean?: Lean
  /** From -1 (left) to 1 (right), and 0 only when no direction was found. None when no one number says it. */
  score?: number | null
  /** The areas in which it goes to the other side, but less strongly. */
  against?: string[]
  /** What it is about, by the Knesset, a person or AI. Nothing to do with `tags`. */
  domains: Topic[]
  domains_by?: 'knesset' | 'person' | 'ai'
  /** Topics that only we give. Left out when there are none. */
  our_topics?: OurTopic[]
  /** Its page has an explanation of ours, because there is no official summary. */
  explained?: boolean
  /** Set when a later law repealed this one. */
  repeal: Repeal | null
  /** Earlier laws that this one repealed. */
  repeals: Repealed[]
  rulings?: Ruling[]
  /** null unless the law, or part of it, is known to be temporary. */
  validity: Validity | null
  /** New, and nobody has checked whether it repeals another law or is temporary. */
  awaiting_check?: boolean
  /** Gone from the Knesset's feed. */
  missing?: boolean
  /** A law with this one's name plus "(ביטול)", until someone checks it. */
  maybe_repealed_by?: LawRef | null
  /** Its analysis was of an older summary. */
  analysis_removed?: boolean
}

/** What the list sends of a law. Empty fields are left out, and useLaws puts them back. */
export type SentLaw = Partial<Law> & Pick<Law, 'id' | 'title'>

export interface Coverage {
  laws: number
  without_summary: number
  /** The first Knesset in which most laws have a summary. */
  summaries_since_term: number | null
}

/** When our laws were last compared with the Knesset's. */
export interface Checked {
  at: string | null
  /** Too long ago. */
  stale: boolean
}

/** Ours, or the start of the Knesset's; a law with neither has no entry. A repealed law has both. */
export type Summaries = Record<string, { plain?: string; official?: string }>

export interface LawDetail extends Law {
  validity: ValidityDetail | null
  tags: TagDetail[]
  plain_summary: string | null
  initiative: string | null
  official_summary: string | null
  source_url: string
  documents: { title: string; format: string; url: string }[]
  analysis_model: string | null
  analysis_partial: boolean
  /** We corrected some of the AI's words. */
  text_corrected?: boolean
  /** The axes of the AI's tags that we left out. */
  left_out_axes?: string[]
  /** What the Knesset's own list says became of an older law. Null when it says nothing clear. */
  official_status?: OfficialStatus | null
  /** Why it has our own topic. */
  our_topic_reason?: string | null
  our_explanation?: Explanation | null
}
/** Ours, by AI. Never an official summary. */
export interface Explanation {
  said: string
  since: string
  /** `since` says what is left of the law, not what changed in it. */
  what_is_left: boolean
  /** The published laws it is from, the oldest first. */
  sources: { year: number; url: string }[]
  checked_on: string
}
export interface OfficialStatus {
  status: 'valid' | 'repealed' | 'expired' | 'outdated'
  ended_on: string | null
  /** The Israeli day on which we read it. */
  read_on: string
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
  /** The name on the label of its party: one for all the names a party had. */
  party: string
}

/** Whose work a picture is. */
export interface Credit {
  address: string
  /** null: nobody knows, and the licence doesn't ask for it. */
  author: string | null
  year: string | null
  licence: string
  licence_url: string | null
  source: string
}
export interface Party {
  name: string
  /** Several for a joint list. None: the name is written. */
  logos: (Credit & { width: number; height: number })[]
}

export type VoteResult = 'for' | 'against' | 'abstained' | 'present'
/** Counted from the list sent with them. */
export type VoteTotals = Record<VoteResult | 'recorded', number>

export interface MemberVote {
  id: number
  name: string
  /** null: a member that day, but not recorded in this vote. */
  result: VoteResult | null
  /** The faction recorded before this one, if the record changed on the day of the vote. */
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

export type RoleKind =
  | 'prime_minister' | 'alternate_prime_minister' | 'acting_prime_minister' | 'deputy_prime_minister' | 'minister' | 'deputy_minister'
  | 'speaker' | 'acting_speaker' | 'deputy_speaker' | 'opposition_head' | 'coalition_chair' | 'faction_chair'
  | 'committee_chair' | 'committee_member' | 'committee_substitute' | 'committee_observer'
/** A committee or a ministry, by the id of its page. */
export interface Named {
  id: number
  name: string
}
/** null: it has no page, since we know only our members' part in it. */
interface MaybePage {
  id: number | null
  name: string
}
interface RolePeriod extends Period {
  /** The role may have started before `start`, which is only the first day we have. */
  maybe_earlier: boolean
  /** `end` is only the latest day on which it can have ended. */
  at_the_latest: boolean
}
/** One role for one unbroken time, in the feed's words. */
export interface Role extends RolePeriod {
  kind: RoleKind
  title: string
  /** Standing in for a minister. The title says so. */
  acting: boolean
  term: number
  /** null outside the government. */
  government: number | null
  /** `parent` is the committee that a subcommittee belongs to. */
  committee: (MaybePage & { parent: string | null }) | null
  ministry: MaybePage | null
  faction: string | null
  /** Ended before the Knessets we cover. */
  older: boolean
}
export interface Holder extends RolePeriod {
  person_id: number
  name: string
  is_member: boolean
  kind: RoleKind
  title: string
  acting: boolean
  government: number | null
}
export interface Ministry extends Named {
  /** The ministry that has its field today, for one without a minister. */
  field_moved_to: Named | null
  /** Over a week in which nobody was its minister, by the feed. */
  gaps: { start: string; end: string; at_the_latest: boolean }[]
  holders: Holder[]
  checked_on: string | null
}
export interface Committee extends Omit<Ministry, 'field_moved_to' | 'gaps'> {
  term: number
  parent: Named | null
  subcommittees: Named[]
}

/** Is in the government now, and is not in the list of the covered Knessets. */
export interface MinisterWithoutPage {
  /** null for someone who was never a member, and has no page. */
  id: number | null
  name: string
  titles: string[]
}
export interface LegislatorItem {
  id: number
  first_name: string
  last_name: string
  factions: FactionPeriod[]
  /** The first of what they do now, beyond being a member. */
  role: { kind: RoleKind; title: string; at: string | null } | null
  /** Every title held in the government now, also of a deputy minister. */
  government_titles: string[]
  /** Ministers and the prime minister, without deputy ministers. */
  in_government: boolean
  /** Those they are on now, by id. */
  committees: number[]
  /** The address of a small photo. */
  small_photo: string | null
  photo_year: string | null
}
/** One of everyone since the first Knesset, with the names of their factions at the time. The latest Knesset first. */
export interface AnyMember {
  id: number
  first_name: string
  last_name: string
  knessets: { term: number; factions: string[] }[]
  small_photo: string | null
  photo_year: string | null
}
/** A role that we show otherwise than the Knesset's data. */
export interface CorrectedRole {
  name: string
  title: string
  start: string
  end: string | null
  /** Only where we show another one, or none. */
  ministry: string | null
  government: number | null
  /** null if the role isn't shown. `ministry`: another name, or '' if none is shown. */
  shown: { title: string; start: string; end: string; at_the_latest: boolean; ministry: string | null; government: number | null } | null
  source: string
  source_url: string | null
}
export interface CorrectedName {
  wrong: string
  right: string
  source: string
}
export interface Corrections {
  roles: CorrectedRole[]
  /** Spelling, wherever it appears in a title. */
  titles: CorrectedName[]
  ministries: CorrectedName[]
}
export interface LawVoteItem {
  law_id: number
  title: string
  date: string
  result: VoteResult | null
}
export interface Legislator extends LegislatorItem {
  photo: Credit | null
  /** Whether they were a member in the Knessets whose votes we have. */
  covered: boolean
  service: Period[]
  /** In the order of display. */
  roles: Role[]
  /** null until the roles were read. */
  checked_on: string | null
  /** The same for the older ones, which are read less often. */
  older_checked_on: string | null
  totals: VoteTotals
  /** Every final vote recorded by name while they served, newest first. */
  votes: LawVoteItem[]
  /** Votes on the day their service began or ended, without a record of them. */
  replaced: LawVoteItem[]
}

/** One number of the trends page: a set of laws. `count` is its size. */
export interface Measure {
  key: string
  label: string
  /** The heading of the list behind the number. */
  list_title: string
  /** Said at the top of the list, when its title isn't enough. */
  list_about: string | null
  /** null only for bills that never became laws: those are counted in the feed, at `source_url`. */
  laws: number[] | null
  source_url: string | null
  count: number
}
export interface Bar extends Measure {
  /** The bars the headline talks about. */
  highlight: boolean
  remark: string | null
  month: {
    /** The Knesset at the end of the month. */
    term: number
    /** Not over on the day of the data. */
    partial: boolean
    /** How much of the month falls in a recess. */
    recess: 'whole' | 'part' | null
  } | null
}
/** Text, with some numbers linked to the list of that key. */
export type Sentence = (string | { list: string; text: string })[]
export interface Chart {
  key: string
  title: string
  definition: Sentence
  period: string
  /** Said first below the chart, when AI made the groups and people haven't confirmed them all. */
  by_ai: string | null
  /** None for a fact without a chart. */
  bars: Bar[]
  recesses: { start: string; end: string }[]
  /** The limits of the data, below the chart. */
  notes: Sentence[]
  /** Lists linked from the sentences only. */
  lists: Measure[]
}
export interface Trends {
  /** null, with no charts, before the data was imported. */
  as_of: string | null
  /** The day of the final vote, by law id. */
  voted_on: Record<string, string>
  charts: Chart[]
}
