import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { buildTimelineEvents } from './events'

const DAY_START = '2026-02-26T04:00:00'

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
    expect(buildTimelineEvents(b).map((e) => e.kind)).toEqual(['sleep', 'meditation', 'walk'])
  })

  it('maps workout types to run/walk and skips others', () => {
    const b = bundle({
      workouts: [
        { type: 'running', start: '2026-02-26T06:00:00', end: '2026-02-26T06:30:00' },
        { type: 'walking', start: '2026-02-26T07:00:00', end: '2026-02-26T07:30:00' },
        { type: 'cycling', start: '2026-02-26T08:00:00', end: '2026-02-26T08:30:00' },
      ],
    })
    expect(buildTimelineEvents(b).map((e) => e.kind)).toEqual(['run', 'walk'])
  })

  it('clamps an event that starts before the 04:00 anchor', () => {
    // Sleep began the prior evening (23:10) and woke at 06:58 of the circadian day.
    const b = bundle({ sleeps: [{ start: '2026-02-25T23:10:00', end: '2026-02-26T06:58:00' }] })
    const [e] = buildTimelineEvents(b)
    expect(e.start).toBe(0) // clamped
    expect(e.end).toBe(178) // 06:58 -> 2h58m after 04:00
    expect(e.startClock).toBe('23:10') // popup keeps the true time
  })
})
