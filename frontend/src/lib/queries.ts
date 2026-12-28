import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { AnyMember, CorrectedRole, Axis, Checked, Committee, Coverage, Law, LawDetail, LawVote, Legislator, LegislatorItem, MinisterWithoutPage, Ministry, Named, SentLaw, Summaries, Trends, Party } from './types'

export const useAxes = () =>
  useQuery({ queryKey: ['axes'], queryFn: () => api.get<Axis[]>('/api/axes') })

const EMPTY: Omit<Law, 'id' | 'title'> = {
  term: null, committee: null, published_at: null, analyzed_at: null, tags: [], domains: [], repeal: null, repeals: [], validity: null,
}
export const useLaws = () =>
  useQuery({ queryKey: ['laws'], queryFn: async () => (await api.get<SentLaw[]>('/api/laws')).map((law): Law => ({ ...EMPTY, ...law })) })
/** How many laws have no official summary, and since when most of them do. */
export const useCoverage = () =>
  useQuery({ queryKey: ['coverage'], queryFn: () => api.get<Coverage>('/api/coverage') })
export const useLaw = (id: string) =>
  useQuery({ queryKey: ['law', id], queryFn: () => api.get<LawDetail>(`/api/laws/${id}`) })

/**
 * All short texts at once, apart from the list to keep that small. Never ask
 * for only the laws on screen: that would reveal what the visitor filtered by.
 */
export const useSummaries = () =>
  useQuery({ queryKey: ['summaries'], queryFn: () => api.get<Summaries>('/api/laws/summaries') })

export const useChecked = () =>
  useQuery({ queryKey: ['checked'], queryFn: () => api.get<Checked>('/api/checked') })

/** null until a law has been chosen as the example and analysed. */
export const useExample = () =>
  useQuery({ queryKey: ['example'], queryFn: () => api.get<LawDetail | null>('/api/laws/example') })

/** Every chart with the laws behind each number, so opening a list from the page doesn't tell the server which. */
export const useTrends = () =>
  useQuery({ queryKey: ['trends'], queryFn: () => api.get<Trends>('/api/trends') })

export const useLawVote = (id: number) =>
  useQuery({ queryKey: ['law-vote', id], queryFn: () => api.get<LawVote>(`/api/laws/${id}/vote`) })
export const useLegislators = () =>
  useQuery({ queryKey: ['legislators'], queryFn: () => api.get<LegislatorItem[]>('/api/legislators') })
/** Everyone since the first Knesset. Only once the page has its own list, so it never waits for this one. */
export const useAllMembers = (enabled: boolean) =>
  useQuery({ queryKey: ['members'], queryFn: () => api.get<AnyMember[]>('/api/members'), enabled })
export const useCorrectedRoles = () =>
  useQuery({ queryKey: ['corrected-roles'], queryFn: () => api.get<CorrectedRole[]>('/api/roles/corrected') })
export const useLegislator = (id: string) =>
  useQuery({ queryKey: ['legislator', id], queryFn: () => api.get<Legislator>(`/api/legislators/${id}`) })

/** The labels of parties, with their logos if the site shows them. */
export const useParties = () =>
  useQuery({ queryKey: ['parties'], queryFn: () => api.get<Party[]>('/api/parties') })

/** The committees of now, for the filter of the members' list. */
export const useCommittees = () =>
  useQuery({ queryKey: ['committees'], queryFn: () => api.get<Named[]>('/api/committees') })
export const useCommittee = (id: string) =>
  useQuery({ queryKey: ['committee', id], queryFn: () => api.get<Committee>(`/api/committees/${id}`) })
export const useMinistry = (id: string) =>
  useQuery({ queryKey: ['ministry', id], queryFn: () => api.get<Ministry>(`/api/ministries/${id}`) })
export const useMinistersWithoutPage = () =>
  useQuery({ queryKey: ['ministers-without-page'], queryFn: () => api.get<MinisterWithoutPage[]>('/api/government/without-a-page') })
