import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { api } from './client'

// Query-key factory keeps cache keys consistent across hooks and prefetch calls.
export const queryKeys = {
  days: ['days'] as const,
  bundle: (day: string) => ['bundle', day] as const,
  summary: (day: string) => ['summary', day] as const,
}

/** The day index drives navigation; it rarely changes within a session. */
export function useDays() {
  return useQuery({
    queryKey: queryKeys.days,
    queryFn: api.listDays,
    staleTime: 5 * 60 * 1000,
  })
}

/** The full bundle for one circadian day. `enabled` guards the no-day case. */
export function useBundle(day: string | null) {
  return useQuery({
    queryKey: queryKeys.bundle(day ?? ''),
    queryFn: () => api.getBundle(day!),
    enabled: day != null,
  })
}

/** The derived summary block for one day — the lightweight header source. */
export function useSummary(day: string | null) {
  return useQuery({
    queryKey: queryKeys.summary(day ?? ''),
    queryFn: () => api.getSummary(day!),
    enabled: day != null,
  })
}

/**
 * Warm the cache for a set of days so navigating to them is instant. Used to
 * prefetch the prev/next neighbors of the current day.
 */
export function usePrefetchSummaries() {
  const queryClient = useQueryClient()
  return useCallback(
    (days: (string | null | undefined)[]) => {
      for (const day of days) {
        if (!day) continue
        queryClient.prefetchQuery({
          queryKey: queryKeys.summary(day),
          queryFn: () => api.getSummary(day),
        })
      }
    },
    [queryClient],
  )
}
