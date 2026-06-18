import type { BundleResponse } from '../api/client'
import { toCircadianMinutes } from './circadian'
import { sleepDetail, sessionDetail, workoutDetail, type EventDetail } from './eventDetails'

// Phase 1 event kinds. Precedence (z, higher draws on top) follows the spec:
// sleep < meditation < run < walk (work/food/coffee are Phase 2).
export type EventKind = 'sleep' | 'meditation' | 'run' | 'walk'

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
  sleep: { label: 'Sleep', z: 1 },
  meditation: { label: 'Meditation', z: 2 },
  run: { label: 'Run', glyph: 'R', z: 3 },
  walk: { label: 'Walk', glyph: 'W', z: 4 },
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

  events.sort((a, b) => a.z - b.z)
  return events
}
