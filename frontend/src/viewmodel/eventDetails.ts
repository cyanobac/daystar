import type { components } from '../api/types.gen'
import { formatHoursMinutes, titleCase } from './format'

// Per-event detail used by the Events-lane tooltip: a title plus label/value
// rows. Durations render as HH:MM. The view-model stays presentation-light — the
// chart turns these rows into tooltip HTML.

type SleepDTO = components['schemas']['SleepDTO']
type SessionDTO = components['schemas']['SessionDTO']
type WorkoutDTO = components['schemas']['WorkoutDTO']
type WorkSessionDTO = components['schemas']['WorkSessionDTO']
type FoodEventDTO = components['schemas']['FoodEventDTO']
type NoteDTO = components['schemas']['NoteDTO']

/** One member of a food/coffee point marker (see viewmodel/events.ts). */
export interface FoodMember {
  kind: 'food' | 'coffee'
  event: FoodEventDTO
}

export interface DetailRow {
  label: string
  value: string
}
export interface EventDetail {
  title: string
  rows: DetailRow[]
}

/** "2026-02-26T06:28:29" -> "06:28" (naive local timestamps). */
function clock(ts: string | null | undefined): string {
  return ts ? ts.slice(11, 16) : '—'
}

/** Whole-second span between two naive-local timestamps, or null if either absent. */
function spanSeconds(start: string | null, end: string | null): number | null {
  if (!start || !end) return null
  return (new Date(end).getTime() - new Date(start).getTime()) / 1000
}

function durSeconds(d: SleepDTO['durations'] | null | undefined, key: string): number | null {
  const v = d?.[key]
  return typeof v === 'number' ? v : null
}

function metricNum(m: Record<string, unknown> | null | undefined, key: string): number | null {
  const v = m?.[key]
  return typeof v === 'number' ? v : null
}

/** "long_sleep" -> "Long Sleep". */
function prettyType(s: string | null | undefined): string | null {
  if (!s) return null
  return s
    .split('_')
    .map((w) => titleCase(w))
    .join(' ')
}

/** Decimal minutes-per-mile -> "9:30 /mi". */
function formatPace(p: number | null | undefined): string | null {
  if (p == null) return null
  let m = Math.floor(p)
  let s = Math.round((p - m) * 60)
  if (s === 60) {
    m += 1
    s = 0
  }
  return `${m}:${String(s).padStart(2, '0')} /mi`
}

// Row pushers that skip absent data so a tooltip lists only what's present.
function pushDur(rows: DetailRow[], label: string, seconds: number | null): void {
  if (seconds != null) rows.push({ label, value: formatHoursMinutes(seconds / 60) })
}
function pushNum(rows: DetailRow[], label: string, value: number | null, unit: string): void {
  if (value != null) rows.push({ label, value: `${value} ${unit}` })
}
function pushText(rows: DetailRow[], label: string, value: string | null): void {
  if (value) rows.push({ label, value })
}

const timeRow = (start: string | null, end: string | null): DetailRow => ({
  label: 'Time',
  value: `${clock(start)}–${clock(end)}`,
})

export function sleepDetail(s: SleepDTO): EventDetail {
  const d = s.durations
  const m = s.metrics
  const rows: DetailRow[] = [timeRow(s.start, s.end)]
  pushDur(rows, 'In bed', durSeconds(d, 'in_bed_seconds'))
  pushDur(rows, 'Asleep', durSeconds(d, 'sleep_seconds'))
  pushDur(rows, 'Deep', durSeconds(d, 'deep_seconds'))
  pushDur(rows, 'REM', durSeconds(d, 'rem_seconds'))
  pushDur(rows, 'Light', durSeconds(d, 'light_seconds'))
  pushDur(rows, 'Awake', durSeconds(d, 'awake_seconds'))
  pushText(rows, 'Efficiency', metricNum(m, 'efficiency') != null ? `${metricNum(m, 'efficiency')}%` : null)
  pushNum(rows, 'Avg HR', metricNum(m, 'avg_hr'), 'bpm')
  pushNum(rows, 'Avg HRV', metricNum(m, 'avg_hrv'), 'ms')
  pushNum(rows, 'Lowest HR', metricNum(m, 'lowest_hr'), 'bpm')
  return { title: prettyType(s.session_type) ?? 'Sleep', rows }
}

export function sessionDetail(s: SessionDTO): EventDetail {
  const m = s.metrics
  const rows: DetailRow[] = [timeRow(s.start, s.end)]
  pushDur(rows, 'Duration', spanSeconds(s.start, s.end))
  pushText(rows, 'Mood', s.mood ? titleCase(s.mood) : null)
  pushNum(rows, 'Avg HR', metricNum(m, 'avg_hr'), 'bpm')
  pushNum(rows, 'Avg HRV', metricNum(m, 'avg_hrv'), 'ms')
  pushNum(rows, 'Lowest HR', metricNum(m, 'lowest_hr'), 'bpm')
  return { title: s.type ? titleCase(s.type) : 'Meditation', rows }
}

export function workoutDetail(w: WorkoutDTO): EventDetail {
  const m = w.metrics
  const rows: DetailRow[] = [timeRow(w.start, w.end)]
  pushDur(rows, 'Duration', spanSeconds(w.start, w.end))
  pushText(rows, 'Distance', w.distance_mi != null ? `${Number(w.distance_mi).toFixed(2)} mi` : null)
  pushText(rows, 'Pace', formatPace(w.pace_min_per_mile as number | null))
  pushNum(rows, 'Avg HR', metricNum(m, 'avg_hr'), 'bpm')
  pushNum(rows, 'Max HR', metricNum(m, 'max_hr'), 'bpm')
  return { title: w.type ? titleCase(w.type) : 'Workout', rows }
}

/** A null end means an open/ongoing work session — show the start then "…". */
function workTimeRow(start: string | null, end: string | null): DetailRow {
  return end ? timeRow(start, end) : { label: 'Time', value: `${clock(start)}–…` }
}

export function workDetail(w: WorkSessionDTO): EventDetail {
  const name = (w.work_type as Record<string, unknown>)?.name
  const rows: DetailRow[] = [workTimeRow(w.start, w.end)]
  pushDur(rows, 'Duration', spanSeconds(w.start, w.end))
  pushText(rows, 'Details', w.details ?? null)
  return { title: typeof name === 'string' && name ? titleCase(name) : 'Work', rows }
}

/** Pull a food event's display name off the permissive nested `food` object. */
function foodName(f: FoodEventDTO): string {
  const name = (f.food as Record<string, unknown>)?.name
  return typeof name === 'string' && name ? name : 'Food'
}

/** A food's quality score (signed int), or null if absent. */
function foodScore(f: FoodEventDTO): number | null {
  const score = (f.food as Record<string, unknown>)?.score
  return typeof score === 'number' ? score : null
}

/** Format a score as a signed value (e.g. +1, 0, -1). */
function signed(n: number): string {
  return n > 0 ? `+${n}` : String(n)
}

/**
 * Combined popover for a food/coffee point marker: one row per item (clock-time
 * label, "name ×qty — details" value), titled by which kinds it contains.
 */
export function foodGroupDetail(members: FoodMember[]): EventDetail {
  const hasFood = members.some((m) => m.kind === 'food')
  const hasCoffee = members.some((m) => m.kind === 'coffee')
  const title =
    hasFood && hasCoffee ? 'Food & Coffee' : hasCoffee ? 'Coffee' : 'Food'
  const rows: DetailRow[] = members.map((m) => {
    const f = m.event
    const qty = typeof f.qty === 'number' && f.qty !== 1 ? ` ×${f.qty}` : ''
    const score = foodScore(f)
    const scoreStr = score != null ? ` · score ${signed(score)}` : ''
    const details = f.details ? ` — ${f.details}` : ''
    return { label: clock(f.start), value: `${foodName(f)}${qty}${scoreStr}${details}` }
  })
  return { title, rows }
}

/**
 * Combined popover for a note point marker: one row per note (clock-time label,
 * "Type — text" value), titled "Note" or "Notes" for a group.
 */
export function noteGroupDetail(notes: NoteDTO[]): EventDetail {
  const title = notes.length > 1 ? 'Notes' : 'Note'
  const rows: DetailRow[] = notes.map((n) => {
    const type = n.note_type ? `${titleCase(n.note_type)} — ` : ''
    return { label: clock(n.timestamp), value: `${type}${n.text ?? ''}` }
  })
  return { title, rows }
}
