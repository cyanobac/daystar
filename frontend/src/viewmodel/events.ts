import type { BundleResponse, FoodEventDTO, NoteDTO, WorkSessionDTO } from '../api/client'
import { toCircadianMinutes } from './circadian'
import {
  sleepDetail,
  sessionDetail,
  workoutDetail,
  workDetail,
  foodGroupDetail,
  noteGroupDetail,
  type EventDetail,
} from './eventDetails'

// Event-bar kinds. Precedence (z, higher draws on top): work sits *under*
// everything (it often brackets naps/meditation/food), then sleep < meditation
// < run < walk. food/coffee are point markers, not bars (see PointMarker).
export type EventKind = 'sleep' | 'meditation' | 'run' | 'walk' | 'work' | 'food' | 'coffee'

/** Kinds that support click-to-zoom; the rest (work/food/coffee) are hover-only. */
export function isZoomableKind(kind: EventKind): boolean {
  return kind === 'sleep' || kind === 'meditation' || kind === 'run' || kind === 'walk'
}

export interface TimelineEvent {
  kind: EventKind
  label: string
  /** clamped circadian minutes within the window [0, windowMin] (for drawing) */
  start: number
  end: number
  /** raw ISO timestamps (unclamped) — used to window the zoom view */
  startTs: string
  endTs: string
  /** wall-clock HH:MM from the raw timestamps (for the popup) */
  startClock: string
  endClock: string
  glyph?: string
  z: number
  /** title + label/value rows for the Events-lane detail tooltip */
  detail: EventDetail
  /** raw source row for click-to-edit (currently only work bars carry it) */
  source?: WorkSessionDTO
}

interface KindStyle {
  label: string
  z: number
  glyph?: string
}

// Color is applied in the chart/components from the active theme (theme.event);
// the view-model stays theme-agnostic. Glyphs only where color alone is
// ambiguous (run vs walk).
const KIND_STYLE: Record<EventKind, KindStyle> = {
  work: { label: 'Work', z: 0 }, // lowest → drawn first → underneath
  sleep: { label: 'Sleep', z: 1 },
  meditation: { label: 'Meditation', z: 2 },
  run: { label: 'Run', glyph: 'R', z: 3 },
  walk: { label: 'Walk', glyph: 'W', z: 4 },
  food: { label: 'Food', glyph: 'F', z: 5 }, // point marker
  coffee: { label: 'Coffee', glyph: 'C', z: 5 }, // point marker
}

/** "2026-02-26T23:10:00" -> "23:10" (timestamps are naive local). */
function clockOf(ts: string): string {
  return ts.slice(11, 16)
}

function makeEvent(
  kind: EventKind,
  startTs: string | null,
  endTs: string | null,
  dayStart: Date,
  windowMin: number,
  detail: EventDetail,
): TimelineEvent | null {
  if (!startTs || !endTs) return null
  // Events can start before the window anchor or end after it; clamp to the
  // visible window for drawing. An event fully outside the window clamps to a
  // zero-or-negative span and is dropped below.
  const start = Math.max(0, toCircadianMinutes(startTs, dayStart))
  const end = Math.min(windowMin, toCircadianMinutes(endTs, dayStart))
  if (end <= start) return null
  const style = KIND_STYLE[kind]
  return {
    kind,
    label: style.label,
    start,
    end,
    startTs,
    endTs,
    startClock: clockOf(startTs),
    endClock: clockOf(endTs),
    glyph: style.glyph,
    z: style.z,
    detail,
  }
}

/**
 * Build a Work bar. Like makeEvent but tolerant of an open session (null `end`):
 * the bar then runs to the window's right edge and the clock shows "…".
 */
function makeWorkEvent(
  session: WorkSessionDTO,
  dayStart: Date,
  windowMin: number,
  detail: EventDetail,
): TimelineEvent | null {
  const startTs = session.start
  const endTs = session.end
  if (!startTs) return null
  const start = Math.max(0, toCircadianMinutes(startTs, dayStart))
  const end = endTs ? Math.min(windowMin, toCircadianMinutes(endTs, dayStart)) : windowMin
  if (end <= start) return null
  const style = KIND_STYLE.work
  return {
    kind: 'work',
    label: style.label,
    start,
    end,
    startTs,
    endTs: endTs ?? startTs, // placeholder; work isn't zoomable
    startClock: clockOf(startTs),
    endClock: endTs ? clockOf(endTs) : '…',
    glyph: style.glyph,
    z: style.z,
    detail,
    source: session, // for click-to-edit
  }
}

/** Map an Apple workout type to a Phase 1 kind, or null to skip it. */
function workoutKind(type: string | null): EventKind | null {
  const t = (type ?? '').toLowerCase()
  if (t.includes('run')) return 'run'
  if (t.includes('walk')) return 'walk'
  return null
}

/**
 * Flatten the bundle's sleep / sessions / workouts into one list of timeline
 * events, sorted by precedence (lowest z first) so that drawing in order leaves
 * higher-precedence bars on top where they overlap.
 */
export function buildTimelineEvents(
  bundle: BundleResponse,
  anchor: Date,
  windowMin: number,
): TimelineEvent[] {
  const dayStart = anchor
  const events: TimelineEvent[] = []

  for (const s of bundle.sleep.all) {
    const e = makeEvent('sleep', s.start, s.end, dayStart, windowMin, sleepDetail(s))
    if (e) events.push(e)
  }
  for (const s of bundle.sessions) {
    const e = makeEvent('meditation', s.start, s.end, dayStart, windowMin, sessionDetail(s))
    if (e) events.push(e)
  }
  for (const w of bundle.workouts) {
    const kind = workoutKind(w.type)
    if (!kind) continue
    const e = makeEvent(kind, w.start, w.end, dayStart, windowMin, workoutDetail(w))
    if (e) events.push(e)
  }
  for (const w of bundle.work) {
    const e = makeWorkEvent(w, dayStart, windowMin, workDetail(w))
    if (e) events.push(e)
  }

  events.sort((a, b) => a.z - b.z)
  return events
}

// --- Point-marker glyphs (food/coffee/note) -----------------------------------

/** Markers within this many minutes of each other merge into one group. */
const MARKER_MERGE_MIN = 15

/** Glyph drawn for a note point marker (notes aren't an EventKind). */
const NOTE_GLYPH = 'N'

/**
 * One food/coffee glyph on the events lane. Items logged within MARKER_MERGE_MIN
 * form a group: they share the group's `atMin` anchor, `slots` (group size) and
 * combined `detail`, and are laid out side-by-side via `slot` (so a coffee+food
 * logged together render "C" "F" adjacent). Each glyph is its own item so it can
 * be clicked to edit its own `event`.
 */
export interface FoodMarker {
  atMin: number // group anchor in clamped circadian minutes (x position)
  slot: number // 0-based position within the group (horizontal stagger)
  slots: number // group size (for centering)
  kind: 'food' | 'coffee'
  glyph: string
  event: FoodEventDTO // for click-to-edit
  detail: EventDetail // the group's combined popover (shared by all members)
}

/**
 * One note glyph on the events lane's marker strip — the same shape as a
 * FoodMarker but carrying a NoteDTO (for click-to-edit). Notes logged within
 * MARKER_MERGE_MIN group + stagger among themselves with a combined popover.
 */
export interface NoteMarker {
  atMin: number
  slot: number
  slots: number
  glyph: string
  note: NoteDTO // for click-to-edit
  detail: EventDetail // the group's combined popover (shared by all members)
}

/**
 * Greedily group time-bucketed points whose `min` falls within `mergeMin` of the
 * group's first member. Input is sorted in place; groups come back in time order.
 */
function groupWithin<T extends { min: number }>(raw: T[], mergeMin: number): T[][] {
  raw.sort((a, b) => a.min - b.min)
  const groups: T[][] = []
  let group: T[] = []
  for (const r of raw) {
    if (group.length > 0 && r.min - group[0].min > mergeMin) {
      groups.push(group)
      group = []
    }
    group.push(r)
  }
  if (group.length > 0) groups.push(group)
  return groups
}

interface RawFood {
  kind: 'food' | 'coffee'
  event: FoodEventDTO
  min: number
}

/**
 * Build food/coffee markers from the bundle's meals + coffee. Events are bucketed
 * onto the circadian X-axis, dropped if outside the window, then greedily grouped
 * when within MARKER_MERGE_MIN of the group's first member. Each group emits one
 * FoodMarker per member (shared anchor/slots/detail, incrementing slot).
 */
export function buildFoodMarkers(
  bundle: BundleResponse,
  anchor: Date,
  windowMin: number,
): FoodMarker[] {
  const raw: RawFood[] = []
  const collect = (events: FoodEventDTO[], kind: 'food' | 'coffee') => {
    for (const e of events) {
      if (!e.start) continue
      const min = toCircadianMinutes(e.start, anchor)
      if (min < 0 || min > windowMin) continue
      raw.push({ kind, event: e, min })
    }
  }
  collect(bundle.meals, 'food')
  collect(bundle.coffee, 'coffee')

  const markers: FoodMarker[] = []
  for (const group of groupWithin(raw, MARKER_MERGE_MIN)) {
    const atMin = group[0].min
    const slots = group.length
    const detail = foodGroupDetail(group.map((r) => ({ kind: r.kind, event: r.event })))
    group.forEach((r, slot) => {
      markers.push({
        atMin,
        slot,
        slots,
        kind: r.kind,
        glyph: KIND_STYLE[r.kind].glyph ?? '?',
        event: r.event,
        detail,
      })
    })
  }
  return markers
}

interface RawNote {
  note: NoteDTO
  min: number
}

/**
 * Build note markers from the bundle's notes, bucketed onto the circadian X-axis
 * at each note's timestamp (dropped if outside the window) and grouped/staggered
 * like food markers. Each group emits one NoteMarker per member with a shared
 * combined popover.
 */
export function buildNoteMarkers(
  bundle: BundleResponse,
  anchor: Date,
  windowMin: number,
): NoteMarker[] {
  const raw: RawNote[] = []
  for (const n of bundle.notes ?? []) {
    if (!n.timestamp) continue
    const min = toCircadianMinutes(n.timestamp, anchor)
    if (min < 0 || min > windowMin) continue
    raw.push({ note: n, min })
  }

  const markers: NoteMarker[] = []
  for (const group of groupWithin(raw, MARKER_MERGE_MIN)) {
    const atMin = group[0].min
    const slots = group.length
    const detail = noteGroupDetail(group.map((r) => r.note))
    group.forEach((r, slot) => {
      markers.push({ atMin, slot, slots, glyph: NOTE_GLYPH, note: r.note, detail })
    })
  }
  return markers
}
