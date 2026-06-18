import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { buildTimelineEvents } from './events'

const DAY_START = '2026-02-26T04:00:00'
const anchor = new Date(DAY_START)
const WINDOW = 1440

function bundle(opts: {
  sleeps?: { start: string; end: string }[]
  sessions?: { start: string; end: string }[]
  workouts?: { type: string; start: string; end: string }[]
}): BundleResponse {
  return {
    day_start: DAY_START,
    sleep: { all: opts.sleeps ?? [] },
    sessions: opts.sessions ?? [],
    workouts: opts.workouts ?? [],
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
})
