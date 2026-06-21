import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { buildTimelineEvents, buildFoodMarkers, buildNoteMarkers, isZoomableKind } from './events'

const DAY_START = '2026-02-26T04:00:00'
const anchor = new Date(DAY_START)
const WINDOW = 1440

function bundle(opts: {
  sleeps?: { start: string; end: string }[]
  sessions?: { start: string; end: string }[]
  workouts?: { type: string; start: string; end: string }[]
  work?: { start: string; end: string | null; work_type?: { name?: string }; details?: string }[]
  meals?: { start: string; food?: { name?: string }; qty?: number; details?: string }[]
  coffee?: { start: string; food?: { name?: string }; qty?: number; details?: string }[]
  notes?: { id?: number; timestamp: string; note_type?: string; text?: string }[]
}): BundleResponse {
  return {
    day_start: DAY_START,
    sleep: { all: opts.sleeps ?? [] },
    sessions: opts.sessions ?? [],
    workouts: opts.workouts ?? [],
    work: opts.work ?? [],
    meals: opts.meals ?? [],
    coffee: opts.coffee ?? [],
    notes: opts.notes ?? [],
  } as unknown as BundleResponse
}

describe('buildTimelineEvents', () => {
  it('orders events by precedence (sleep < meditation < run < walk)', () => {
    const b = bundle({
      workouts: [{ type: 'walking', start: '2026-02-26T09:00:00', end: '2026-02-26T09:30:00' }],
      sleeps: [{ start: '2026-02-26T05:00:00', end: '2026-02-26T06:00:00' }],
      sessions: [{ start: '2026-02-26T08:00:00', end: '2026-02-26T08:20:00' }],
    })
    expect(buildTimelineEvents(b, anchor, WINDOW).map((e) => e.kind)).toEqual(['sleep', 'meditation', 'walk'])
  })

  it('maps workout types to run/walk and skips others', () => {
    const b = bundle({
      workouts: [
        { type: 'running', start: '2026-02-26T06:00:00', end: '2026-02-26T06:30:00' },
        { type: 'walking', start: '2026-02-26T07:00:00', end: '2026-02-26T07:30:00' },
        { type: 'cycling', start: '2026-02-26T08:00:00', end: '2026-02-26T08:30:00' },
      ],
    })
    expect(buildTimelineEvents(b, anchor, WINDOW).map((e) => e.kind)).toEqual(['run', 'walk'])
  })

  it('clamps an event that starts before the 04:00 anchor', () => {
    // Sleep began the prior evening (23:10) and woke at 06:58 of the circadian day.
    const b = bundle({ sleeps: [{ start: '2026-02-25T23:10:00', end: '2026-02-26T06:58:00' }] })
    const [e] = buildTimelineEvents(b, anchor, WINDOW)
    expect(e.start).toBe(0) // clamped
    expect(e.end).toBe(178) // 06:58 -> 2h58m after 04:00
    expect(e.startClock).toBe('23:10') // popup keeps the true time
  })

  it('reveals the full pre-04:00 sleep onset when the anchor is shifted earlier', () => {
    // Same sleep, but anchor moved 6h earlier (e.g. 36h mode centering) to 22:00
    // the prior evening, so the 23:10 onset is now a visible minute, not clamped.
    const earlier = new Date('2026-02-25T22:00:00')
    const b = bundle({ sleeps: [{ start: '2026-02-25T23:10:00', end: '2026-02-26T06:58:00' }] })
    const [e] = buildTimelineEvents(b, earlier, 2160)
    expect(e.start).toBe(70) // 23:10 is 70 min after the 22:00 anchor — no clip
    expect(e.end).toBe(538) // 06:58 is 8h58m after 22:00
  })

  it('drops an event entirely outside the window', () => {
    // A nap well after the 24h window end is clamped away.
    const b = bundle({ sleeps: [{ start: '2026-02-27T05:00:00', end: '2026-02-27T06:00:00' }] })
    expect(buildTimelineEvents(b, anchor, WINDOW)).toEqual([])
  })

  it('draws Work under everything else (lowest precedence)', () => {
    const b = bundle({
      work: [{ start: '2026-02-26T09:00:00', end: '2026-02-26T17:00:00' }],
      sessions: [{ start: '2026-02-26T10:00:00', end: '2026-02-26T10:20:00' }],
    })
    expect(buildTimelineEvents(b, anchor, WINDOW).map((e) => e.kind)).toEqual(['work', 'meditation'])
  })

  it('clamps an open work session (null end) to the window edge', () => {
    const b = bundle({ work: [{ start: '2026-02-26T09:00:00', end: null }] })
    const [e] = buildTimelineEvents(b, anchor, WINDOW)
    expect(e.kind).toBe('work')
    expect(e.end).toBe(WINDOW) // runs to the right edge
    expect(e.endClock).toBe('…')
  })
})

describe('isZoomableKind', () => {
  it('zooms sleep/meditation/run/walk but not work/food/coffee', () => {
    expect(['sleep', 'meditation', 'run', 'walk'].every(isZoomableKind)).toBe(true)
    expect(['work', 'food', 'coffee'].some(isZoomableKind)).toBe(false)
  })
})

describe('buildFoodMarkers', () => {
  it('groups foods/coffee within 15 minutes (shared anchor/slots/detail, staggered slots)', () => {
    const b = bundle({
      coffee: [{ start: '2026-02-26T08:00:00', food: { name: 'Coffee' } }],
      meals: [{ start: '2026-02-26T08:10:00', food: { name: 'Oatmeal' } }],
    })
    const markers = buildFoodMarkers(b, anchor, WINDOW)
    expect(markers).toHaveLength(2) // one item per glyph
    expect(markers.map((m) => m.glyph)).toEqual(['C', 'F']) // time order
    expect(markers.map((m) => m.slot)).toEqual([0, 1]) // staggered
    expect(markers.every((m) => m.slots === 2)).toBe(true)
    expect(markers[0].atMin).toBe(markers[1].atMin) // shared anchor
    expect(markers[0].detail).toBe(markers[1].detail) // shared combined popover
    expect(markers[0].detail.title).toBe('Food & Coffee')
  })

  it('keeps foods more than 15 minutes apart as separate single-slot markers', () => {
    const b = bundle({
      meals: [
        { start: '2026-02-26T08:00:00', food: { name: 'Toast' } },
        { start: '2026-02-26T08:20:00', food: { name: 'Apple' } },
      ],
    })
    const markers = buildFoodMarkers(b, anchor, WINDOW)
    expect(markers).toHaveLength(2)
    expect(markers.every((m) => m.slots === 1 && m.slot === 0)).toBe(true)
  })

  it('carries the raw event for click-to-edit', () => {
    const b = bundle({ meals: [{ start: '2026-02-26T08:00:00', food: { name: 'Toast' } }] })
    const [m] = buildFoodMarkers(b, anchor, WINDOW)
    expect(m.event.start).toBe('2026-02-26T08:00:00')
  })

  it('drops foods outside the window', () => {
    const b = bundle({ coffee: [{ start: '2026-02-27T10:00:00', food: { name: 'Coffee' } }] })
    expect(buildFoodMarkers(b, anchor, WINDOW)).toEqual([])
  })
})

describe('buildNoteMarkers', () => {
  it('places a note glyph at its timestamp, carrying the note for click-to-edit', () => {
    const b = bundle({
      notes: [{ id: 7, timestamp: '2026-02-26T09:00:00', note_type: 'day', text: 'Felt great' }],
    })
    const markers = buildNoteMarkers(b, anchor, WINDOW)
    expect(markers).toHaveLength(1)
    expect(markers[0].glyph).toBe('N')
    expect(markers[0].atMin).toBe(300) // 09:00 -> 5h after 04:00
    expect(markers[0].note.id).toBe(7)
    expect(markers[0].detail.title).toBe('Note')
  })

  it('groups notes within 15 minutes (shared anchor/detail, staggered slots)', () => {
    const b = bundle({
      notes: [
        { id: 1, timestamp: '2026-02-26T09:00:00', text: 'first' },
        { id: 2, timestamp: '2026-02-26T09:10:00', text: 'second' },
      ],
    })
    const markers = buildNoteMarkers(b, anchor, WINDOW)
    expect(markers.map((m) => m.slot)).toEqual([0, 1])
    expect(markers.every((m) => m.slots === 2)).toBe(true)
    expect(markers[0].atMin).toBe(markers[1].atMin)
    expect(markers[0].detail).toBe(markers[1].detail)
    expect(markers[0].detail.title).toBe('Notes')
  })

  it('drops notes outside the window', () => {
    const b = bundle({ notes: [{ timestamp: '2026-02-27T10:00:00', text: 'late' }] })
    expect(buildNoteMarkers(b, anchor, WINDOW)).toEqual([])
  })
})
