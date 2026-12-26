import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Axis, Law, LawDetail } from './types'

export const useAxes = () =>
  useQuery({ queryKey: ['axes'], queryFn: () => api.get<Axis[]>('/api/axes') })
export const useLaws = () =>
  useQuery({ queryKey: ['laws'], queryFn: () => api.get<Law[]>('/api/laws') })
export const useLaw = (id: string) =>
  useQuery({ queryKey: ['law', id], queryFn: () => api.get<LawDetail>(`/api/laws/${id}`) })

export const formatDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString('he-IL', { dateStyle: 'medium' }) : ''
