import { useQuery } from '@tanstack/react-query'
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
