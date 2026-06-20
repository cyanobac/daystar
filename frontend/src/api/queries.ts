import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef } from 'react'
import {
  api,
  type FoodCreateRequest,
  type NoteCreateRequest,
  type WorkCreateRequest,
} from './client'

// Query-key factory keeps cache keys consistent across hooks and prefetch calls.
export const queryKeys = {
  days: ['days'] as const,
  bundle: (day: string) => ['bundle', day] as const,
  foodTypes: ['food-types'] as const,
  foodsRecent: (limit: number, offset: number) => ['foods-recent', limit, offset] as const,
  workTypes: ['work-types'] as const,
  workRecent: (limit: number, offset: number) => ['work-recent', limit, offset] as const,
  workOpen: ['work-open'] as const,
  notesRecent: (limit: number, offset: number) => ['notes-recent', limit, offset] as const,
  ensure: (day: string) => ['ensure', day] as const,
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

/**
 * Kick off a background assemble+import for a day. On success we don't yet have
 * data — the job is only *running* — so polling is left to `useEnsureStatus`,
 * which invalidates the day index + bundles once the job finishes.
 */
export function useEnsureDay() {
  return useMutation({
    mutationFn: ({ day, force = false }: { day: string; force?: boolean }) =>
      api.ensureDay(day, force),
  })
}

/**
 * Poll the on-demand fetch job for `day` while it's running. When the job
 * settles (done/error), the day index and bundle caches are invalidated so the
 * freshly-imported data flows into the view. `enabled` gates polling to the
 * day we actually triggered a fetch for.
 */
export function useEnsureStatus(day: string | null, enabled: boolean) {
  const queryClient = useQueryClient()
  const settledRef = useRef<string | null>(null)

  const query = useQuery({
    queryKey: queryKeys.ensure(day ?? ''),
    queryFn: () => api.getEnsureStatus(day!),
    enabled: enabled && day != null,
    refetchInterval: (q) => (q.state.data?.status === 'running' ? 1000 : false),
  })

  const status = query.data?.status
  useEffect(() => {
    if (day == null) return
    if ((status === 'done' || status === 'error') && settledRef.current !== day) {
      settledRef.current = day
      queryClient.invalidateQueries({ queryKey: queryKeys.days })
      queryClient.invalidateQueries({ queryKey: ['bundle'] })
    }
    if (status === 'running' || status === 'idle') {
      // A new run for this day re-arms the settle handler.
      if (settledRef.current === day) settledRef.current = null
    }
  }, [day, status, queryClient])

  return query
}

const FOODS_PAGE_SIZE = 50

/** The food catalog for the picker — static within a session. */
export function useFoodTypes() {
  return useQuery({
    queryKey: queryKeys.foodTypes,
    queryFn: api.getFoodTypes,
    staleTime: 5 * 60 * 1000,
  })
}

/** One page (50) of recent food events, newest first. `page` steps by 50. */
export function useRecentFoods(page: number) {
  const offset = page * FOODS_PAGE_SIZE
  return useQuery({
    queryKey: queryKeys.foodsRecent(FOODS_PAGE_SIZE, offset),
    queryFn: () => api.getRecentFoods(FOODS_PAGE_SIZE, offset),
  })
}

/**
 * Invalidate every cached query touched by a food add/delete: the recent-foods
 * pages (so the list refreshes) and the day bundles (so the timeline + chips
 * pick up the new/removed event).
 */
function useInvalidateFoods() {
  const queryClient = useQueryClient()
  return useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ['foods-recent'] })
    queryClient.invalidateQueries({ queryKey: ['bundle'] })
  }, [queryClient])
}

/** Log one food event, then refresh the recent list + day bundles. */
export function useCreateFood() {
  const invalidate = useInvalidateFoods()
  return useMutation({
    mutationFn: (body: FoodCreateRequest) => api.createFood(body),
    onSuccess: invalidate,
  })
}

/** Update one food event in place, then refresh the recent list + day bundles. */
export function useUpdateFood() {
  const invalidate = useInvalidateFoods()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: FoodCreateRequest }) =>
      api.updateFood(id, body),
    onSuccess: invalidate,
  })
}

/** Delete one food event, then refresh the recent list + day bundles. */
export function useDeleteFood() {
  const invalidate = useInvalidateFoods()
  return useMutation({
    mutationFn: (id: number) => api.deleteFood(id),
    onSuccess: invalidate,
  })
}

const WORK_PAGE_SIZE = 50

/** The work-type catalog for the picker — static within a session. */
export function useWorkTypes() {
  return useQuery({
    queryKey: queryKeys.workTypes,
    queryFn: api.getWorkTypes,
    staleTime: 5 * 60 * 1000,
  })
}

/** One page (50) of recent work sessions, newest first. `page` steps by 50. */
export function useRecentWorkSessions(page: number) {
  const offset = page * WORK_PAGE_SIZE
  return useQuery({
    queryKey: queryKeys.workRecent(WORK_PAGE_SIZE, offset),
    queryFn: () => api.getRecentWorkSessions(WORK_PAGE_SIZE, offset),
  })
}

/**
 * The currently-open work session (or null). The Work Entry screen reads this on
 * open to prefill an in-progress session for completion. Always refetched on
 * mount (`staleTime: 0`) so a freshly-started session resumes correctly.
 */
export function useOpenWorkSession() {
  return useQuery({
    queryKey: queryKeys.workOpen,
    queryFn: api.getOpenWorkSession,
    staleTime: 0,
  })
}

/**
 * Invalidate every cached query touched by a work add/update/delete: the
 * recent-work pages (so the list refreshes), the open-session query (so a
 * started/completed session resumes correctly), and the day bundles (so the day
 * view picks up the change once work is rendered there).
 */
function useInvalidateWork() {
  const queryClient = useQueryClient()
  return useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ['work-recent'] })
    queryClient.invalidateQueries({ queryKey: queryKeys.workOpen })
    queryClient.invalidateQueries({ queryKey: ['bundle'] })
  }, [queryClient])
}

/** Log one work session, then refresh the recent list + day bundles. */
export function useCreateWorkSession() {
  const invalidate = useInvalidateWork()
  return useMutation({
    mutationFn: (body: WorkCreateRequest) => api.createWorkSession(body),
    onSuccess: invalidate,
  })
}

/** Update one work session in place, then refresh the recent list + day bundles. */
export function useUpdateWorkSession() {
  const invalidate = useInvalidateWork()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: WorkCreateRequest }) =>
      api.updateWorkSession(id, body),
    onSuccess: invalidate,
  })
}

/** Delete one work session, then refresh the recent list + day bundles. */
export function useDeleteWorkSession() {
  const invalidate = useInvalidateWork()
  return useMutation({
    mutationFn: (id: number) => api.deleteWorkSession(id),
    onSuccess: invalidate,
  })
}

const NOTES_PAGE_SIZE = 50

/** One page (50) of recent notes, newest first. `page` steps by 50. */
export function useRecentNotes(page: number) {
  const offset = page * NOTES_PAGE_SIZE
  return useQuery({
    queryKey: queryKeys.notesRecent(NOTES_PAGE_SIZE, offset),
    queryFn: () => api.getRecentNotes(NOTES_PAGE_SIZE, offset),
  })
}

/**
 * Invalidate every cached query touched by a note add/update/delete: the
 * recent-notes pages (so the list refreshes) and the day bundles (so the day
 * view picks up the change once notes are rendered there).
 */
function useInvalidateNotes() {
  const queryClient = useQueryClient()
  return useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ['notes-recent'] })
    queryClient.invalidateQueries({ queryKey: ['bundle'] })
  }, [queryClient])
}

/** Log one note, then refresh the recent list + day bundles. */
export function useCreateNote() {
  const invalidate = useInvalidateNotes()
  return useMutation({
    mutationFn: (body: NoteCreateRequest) => api.createNote(body),
    onSuccess: invalidate,
  })
}

/** Update one note in place, then refresh the recent list + day bundles. */
export function useUpdateNote() {
  const invalidate = useInvalidateNotes()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: NoteCreateRequest }) =>
      api.updateNote(id, body),
    onSuccess: invalidate,
  })
}

/** Delete one note, then refresh the recent list + day bundles. */
export function useDeleteNote() {
  const invalidate = useInvalidateNotes()
  return useMutation({
    mutationFn: (id: number) => api.deleteNote(id),
    onSuccess: invalidate,
  })
}
