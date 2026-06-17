import type { BundleResponse } from '../api/client'
import { EVENT_COLORS } from '../theme/colors'
import { CIRCADIAN_MINUTES, toCircadianMinutes } from './circadian'

// Phase 1 event kinds. Precedence (z, higher draws on top) follows the spec:
// sleep < meditation < run < walk (work/food/coffee are Phase 2).
export type EventKind = 'sleep' | 'meditation' | 'run' | 'walk'

export interface TimelineEvent {
  kind: EventKind
  label: string
  /** clamped circadian minutes within [0, 1440] (for drawing) */
  start: number
  end: number
  /** wall-clock HH:MM from the raw timestamps (for the popup) */
  startClock: string
  endClock: string
  color: string
  glyph?: string
  z: number
}

interface KindStyle {
  label: string
  color: string
  z: number
  glyph?: string
}

// Color-first; glyphs only where color alone is ambiguous (run vs walk).
const KIND_STYLE: Record<EventKind, KindStyle> = {
  sleep: { label: 'Sleep', color: EVENT_COLORS.sleep, z: 1 },
  meditation: { label: 'Meditation', color: EVENT_COLORS.meditation, z: 2 },
  run: { label: 'Run', color: EVENT_COLORS.run, glyph: 'R', z: 3 },
  walk: { label: 'Walk', color: EVENT_COLORS.walk, glyph: 'W', z: 4 },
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
): TimelineEvent | null {
  if (!startTs || !endTs) return null
  // Events can start before the 04:00 anchor (e.g. a sleep that began the prior
  // evening) or end after it; clamp to the visible day for drawing.
  const start = Math.max(0, toCircadianMinutes(startTs, dayStart))
  const end = Math.min(CIRCADIAN_MINUTES, toCircadianMinutes(endTs, dayStart))
  if (end <= start) return null
  const style = KIND_STYLE[kind]
  return {
    kind,
    label: style.label,
    start,
    end,
    startClock: clockOf(startTs),
    endClock: clockOf(endTs),
    color: style.color,
    glyph: style.glyph,
    z: style.z,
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
export function buildTimelineEvents(bundle: BundleResponse): TimelineEvent[] {
  const dayStart = new Date(bundle.day_start)
  const events: TimelineEvent[] = []

  for (const s of bundle.sleep.all) {
    const e = makeEvent('sleep', s.start, s.end, dayStart)
    if (e) events.push(e)
  }
  for (const s of bundle.sessions) {
    const e = makeEvent('meditation', s.start, s.end, dayStart)
    if (e) events.push(e)
  }
  for (const w of bundle.workouts) {
    const kind = workoutKind(w.type)
    if (!kind) continue
    const e = makeEvent(kind, w.start, w.end, dayStart)
    if (e) events.push(e)
  }

  events.sort((a, b) => a.z - b.z)
  return events
}
