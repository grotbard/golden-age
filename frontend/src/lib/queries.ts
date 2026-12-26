import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Axis, Checked, Law, LawDetail, LawVote, Legislator, LegislatorItem, Summaries, Trends } from './types'

export const useAxes = () =>
  useQuery({ queryKey: ['axes'], queryFn: () => api.get<Axis[]>('/api/axes') })
export const useLaws = () =>
  useQuery({ queryKey: ['laws'], queryFn: () => api.get<Law[]>('/api/laws') })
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
export const useLegislator = (id: string) =>
  useQuery({ queryKey: ['legislator', id], queryFn: () => api.get<Legislator>(`/api/legislators/${id}`) })
