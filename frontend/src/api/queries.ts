import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { api } from './client'

// Query-key factory keeps cache keys consistent across hooks and prefetch calls.
export const queryKeys = {
  days: ['days'] as const,
  bundle: (day: string) => ['bundle', day] as const,
}

/** The day index drives navigation; it rarely changes within a session. */
export function useDays() {
  return useQuery({
    queryKey: queryKeys.days,
    queryFn: api.listDays,
    staleTime: 5 * 60 * 1000,
  })
}

/**
 * The full bundle for one circadian day — the day view's single data source
 * (chart + header summary both read from it). `enabled` guards the no-day case.
 */
export function useBundle(day: string | null) {
  return useQuery({
    queryKey: queryKeys.bundle(day ?? ''),
    queryFn: () => api.getBundle(day!),
    enabled: day != null,
  })
}

/**
 * Fetch a set of circadian-day bundles in parallel for a multi-day window
 * (36h/48h, or a 24h window offset across the 04:00 boundary). Reuses
 * `queryKeys.bundle`, so each day stays cache-shared with `useBundle`/prefetch —
 * the common single-day window does no extra work. Missing (gap) days should be
 * filtered out by the caller before calling this.
 */
export function useBundleWindow(dates: string[]) {
  return useQueries({
    queries: dates.map((day) => ({
      queryKey: queryKeys.bundle(day),
      queryFn: () => api.getBundle(day),
    })),
  })
}

/**
 * Warm the cache for a set of days so navigating to them is instant. Used to
 * prefetch the prev/next neighbors of the current day.
 */
export function usePrefetchBundles() {
  const queryClient = useQueryClient()
  return useCallback(
    (days: (string | null | undefined)[]) => {
      for (const day of days) {
        if (!day) continue
        queryClient.prefetchQuery({
          queryKey: queryKeys.bundle(day),
          queryFn: () => api.getBundle(day),
        })
      }
    },
    [queryClient],
  )
}
