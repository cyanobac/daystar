import type { BundleResponse } from '../api/client'
import { toCircadianMinutes } from './circadian'
import {
  sleepDetail,
  sessionDetail,
  workoutDetail,
  workDetail,
  foodGroupDetail,
  type EventDetail,
  type FoodMember,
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
  startTs: string | null,
  endTs: string | null,
  dayStart: Date,
  windowMin: number,
  detail: EventDetail,
): TimelineEvent | null {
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
    const e = makeWorkEvent(w.start, w.end, dayStart, windowMin, workDetail(w))
    if (e) events.push(e)
  }

  events.sort((a, b) => a.z - b.z)
  return events
}

// --- Food/Coffee point markers ------------------------------------------------

/** Foods/coffee within this many minutes of each other merge into one marker. */
const MARKER_MERGE_MIN = 15

/**
 * A point marker on the events lane for one or more foods/coffees logged close
 * together (within MARKER_MERGE_MIN). `members` keep their own kind/glyph so the
 * chart can draw e.g. "C" and "F" side-by-side; `detail` is the combined popover.
 */
export interface PointMarker {
  atMin: number // clamped circadian minutes (x position) = earliest member
  atTs: string
  members: { kind: 'food' | 'coffee'; glyph: string; clock: string }[]
  detail: EventDetail
}

interface RawFood {
  kind: 'food' | 'coffee'
  event: FoodMember['event']
  min: number
}

/**
 * Group the bundle's meals + coffee into point markers. Events are bucketed onto
 * the circadian X-axis, dropped if outside the window, then greedily merged when
 * within MARKER_MERGE_MIN of the current group's first member.
 */
export function buildFoodMarkers(
  bundle: BundleResponse,
  anchor: Date,
  windowMin: number,
): PointMarker[] {
  const raw: RawFood[] = []
  const collect = (events: FoodMember['event'][], kind: 'food' | 'coffee') => {
    for (const e of events) {
      if (!e.start) continue
      const min = toCircadianMinutes(e.start, anchor)
      if (min < 0 || min > windowMin) continue
      raw.push({ kind, event: e, min })
    }
  }
  collect(bundle.meals, 'food')
  collect(bundle.coffee, 'coffee')
  raw.sort((a, b) => a.min - b.min)

  const markers: PointMarker[] = []
  let group: RawFood[] = []
  const flush = () => {
    if (group.length === 0) return
    const members = group.map((r) => ({
      kind: r.kind,
      glyph: KIND_STYLE[r.kind].glyph ?? '?',
      clock: r.event.start ? clockOf(r.event.start) : '',
    }))
    const first = group[0]
    markers.push({
      atMin: first.min,
      atTs: first.event.start ?? '',
      members,
      detail: foodGroupDetail(group.map((r) => ({ kind: r.kind, event: r.event }))),
    })
    group = []
  }
  for (const r of raw) {
    if (group.length > 0 && r.min - group[0].min > MARKER_MERGE_MIN) flush()
    group.push(r)
  }
  flush()
  return markers
}
