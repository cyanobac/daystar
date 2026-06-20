// Pure helpers for the work-session quick-entry screen (the tested core; the
// React components wire these into state). Mirrors viewmodel/foods.ts, adapted
// for duration events (start + end) instead of point events. Reuses the generic
// date/string helpers from foods.ts to avoid duplication.

import type { WorkTypeDTO } from '../api/client'
import { nowDateTime, splitNaiveTs } from './foods'

/**
 * Default work type. The catalog isn't pinned like Coffee=1, but `daystar` is
 * id 1 and by far the most-used; the entry screen falls back to the first
 * catalog entry if id 1 is ever absent.
 */
export const DEFAULT_WORK_TYPE_ID = 1

export interface WorkFormState {
  date: string // YYYY-MM-DD (start date; the native date input)
  startTime: string // HH:MM
  endTime: string // HH:MM, or '' for an open/ongoing session
  typeId: number
  details: string
}

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

/** Add `days` to a YYYY-MM-DD date string, returning YYYY-MM-DD (local, no TZ). */
function addDays(date: string, days: number): string {
  const [y, m, d] = date.split('-').map(Number)
  const dt = new Date(y, m - 1, d + days)
  return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`
}

/** Normalize a native time input ("HH:MM") to "HH:MM:SS". */
function hhmmss(time: string): string {
  return time.length === 5 ? `${time}:00` : time
}

/**
 * Combine the start date + start/end times into the naive-local ISO strings the
 * API stores. `end < start` rolls the end to the **next calendar day** (a
 * session crossing midnight); a blank `endTime` yields `end_ts = null` (an
 * open/ongoing session). HH:MM strings compare lexicographically since both are
 * zero-padded.
 */
export function toStartEndTs(
  date: string,
  startTime: string,
  endTime: string,
): { start_ts: string; end_ts: string | null } {
  const start_ts = `${date}T${hhmmss(startTime)}`
  if (!endTime) return { start_ts, end_ts: null }
  const endDate = endTime < startTime ? addDays(date, 1) : date
  return { start_ts, end_ts: `${endDate}T${hhmmss(endTime)}` }
}

/**
 * Sort the catalog by `name` and substring-filter across name + description.
 * Empty query returns the full sorted list.
 */
export function filterWorkTypes(list: WorkTypeDTO[], query: string): WorkTypeDTO[] {
  const sorted = [...list].sort((a, b) => a.name.localeCompare(b.name))
  const q = query.trim().toLowerCase()
  if (!q) return sorted
  return sorted.filter((w) => `${w.name} ${w.description ?? ''}`.toLowerCase().includes(q))
}

/**
 * After a submit: reset the work type to the default and details to "" but KEEP
 * the date + start/end times (fast multi-entry across the same span).
 */
export function resetWorkFormKeepingDateRange(prev: WorkFormState): WorkFormState {
  return { ...prev, typeId: DEFAULT_WORK_TYPE_ID, details: '' }
}

/**
 * Fill the form from a copied work row. By default the times are refreshed to
 * now; but when the user has already changed the date/times away from the
 * auto-prefilled now (`keepDateRange: true`), preserve their chosen span.
 */
export function copyIntoWorkForm(
  prev: WorkFormState,
  copied: { typeId: number; details: string },
  opts: { keepDateRange: boolean; now?: Date },
): WorkFormState {
  const range = opts.keepDateRange
    ? { date: prev.date, startTime: prev.startTime, endTime: prev.endTime }
    : freshRange(opts.now)
  return { ...range, typeId: copied.typeId, details: copied.details }
}

/**
 * The date + start/end times for a fresh entry: Start = now, **End blank**. A
 * blank End makes the default action a "clock-in" (an open session); fill End
 * (or resume the session later) to complete it.
 */
function freshRange(now?: Date): Pick<WorkFormState, 'date' | 'startTime' | 'endTime'> {
  const { date, time } = nowDateTime(now)
  return { date, startTime: time, endTime: '' }
}

/** A fresh, empty form: Start = now, End blank (open), default type. */
export function initialWorkFormState(now: Date = new Date()): WorkFormState {
  return { ...freshRange(now), typeId: DEFAULT_WORK_TYPE_ID, details: '' }
}

/**
 * Build a form state from an existing work session for **editing** — keeps the
 * row's own date + start/end times. Sessions under 24h round-trip cleanly
 * through `toStartEndTs` (a next-day end shows as `endTime < startTime`). An
 * open session (no end) loads a blank end time.
 */
export function editWorkFormFromSession(
  session: { start: string | null; end: string | null; typeId: number; details: string },
  now: Date = new Date(),
): WorkFormState {
  const start = session.start ? splitNaiveTs(session.start) : nowDateTime(now)
  const endTime = session.end ? splitNaiveTs(session.end).time : ''
  return {
    date: start.date,
    startTime: start.time,
    endTime,
    typeId: session.typeId,
    details: session.details,
  }
}

/** The initial state for the Work Entry screen (add-mode, or resuming an open session). */
export interface WorkEntryInit {
  form: WorkFormState
  editingId: number | null
  editBaseline: WorkFormState | null
  dateRangeDirty: boolean
}

/**
 * Compute the form's initial state on entering the Work Entry screen. With an
 * open session (one with no end), prefill it as an **edit** with End set to now,
 * so a single Update completes it — the baseline keeps the stored blank End, so
 * Update is enabled immediately. With no open session, a fresh add-mode form.
 *
 * (For a session open across days, the Date stays the start day and the next-day
 * rollover handles spans under 24h; longer ones need the Date adjusted by hand.)
 */
export function workEntryInit(
  openSession: {
    id: number
    start: string | null
    end: string | null
    typeId: number
    details: string
  } | null,
  now: Date = new Date(),
): WorkEntryInit {
  if (!openSession) {
    return {
      form: initialWorkFormState(now),
      editingId: null,
      editBaseline: null,
      dateRangeDirty: false,
    }
  }
  const baseline = editWorkFormFromSession(openSession, now) // endTime '' (open)
  const { time } = nowDateTime(now)
  return {
    form: { ...baseline, endTime: time }, // prefill End = now → Update completes it
    editingId: openSession.id,
    editBaseline: baseline,
    dateRangeDirty: true,
  }
}

/**
 * Initial Work Entry state for **editing a specific session** (e.g. clicked from
 * the day view), as opposed to resuming the open session. Loads the row as-is
 * (its real end, not now) into edit mode.
 */
export function workEntryEditInit(
  session: {
    id: number
    start: string | null
    end: string | null
    typeId: number
    details: string
  },
  now: Date = new Date(),
): WorkEntryInit {
  const form = editWorkFormFromSession(session, now)
  return { form, editingId: session.id, editBaseline: form, dateRangeDirty: true }
}

/** Field-wise equality — used to keep the Update button disabled until a change. */
export function workFormsEqual(a: WorkFormState, b: WorkFormState): boolean {
  return (
    a.date === b.date &&
    a.startTime === b.startTime &&
    a.endTime === b.endTime &&
    a.typeId === b.typeId &&
    a.details === b.details
  )
}
