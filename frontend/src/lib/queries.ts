import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Axis, Law, LawDetail, Summaries } from './types'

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

/** null until a law has been chosen as the example and analysed. */
export const useExample = () =>
  useQuery({ queryKey: ['example'], queryFn: () => api.get<LawDetail | null>('/api/laws/example') })
