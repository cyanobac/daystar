import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { combineBundles } from './combineBundles'

function bundle(opts: {
  day: string
  sleeps?: unknown[]
  hrSamples?: unknown[]
  stress?: unknown[]
  hr?: { min: number | null; max: number | null }
  hrv?: { min: number | null; max: number | null }
}): BundleResponse {
  return {
    day: opts.day,
    day_start: `${opts.day}T04:00:00`,
    sleep: { all: opts.sleeps ?? [], primary_id: null, nap_ids: [], carryover_ids: [] },
    sessions: [],
    workouts: [],
    meals: [],
    coffee: [],
    notes: [],
    work: [],
    timeseries: {
      daily_hr_samples: opts.hrSamples ?? [],
      stress_samples: opts.stress ?? [],
    },
    summary: {
      physiology: {
        hr: { min: opts.hr?.min ?? null, max: opts.hr?.max ?? null },
        hrv: { min: opts.hrv?.min ?? null, max: opts.hrv?.max ?? null },
      },
    },
  } as unknown as BundleResponse
}

describe('combineBundles', () => {
  it('returns the primary unchanged for a single bundle', () => {
    const b = bundle({ day: '2026-02-26' })
    expect(combineBundles([b], b)).toBe(b)
  })

  it('concatenates events and timeseries across bundles', () => {
    const prev = bundle({
      day: '2026-02-25',
      sleeps: [{ id: 'a' }],
      hrSamples: [{ timestamp: 't1' }],
      stress: [{ timestamp: 's1' }],
    })
    const cur = bundle({
      day: '2026-02-26',
      sleeps: [{ id: 'b' }],
      hrSamples: [{ timestamp: 't2' }],
      stress: [{ timestamp: 's2' }],
    })
    const combined = combineBundles([prev, cur], cur)
    expect(combined.sleep.all.map((s) => (s as { id: string }).id)).toEqual(['a', 'b'])
    expect(combined.timeseries.daily_hr_samples).toHaveLength(2)
    expect(combined.timeseries.stress_samples).toHaveLength(2)
    // primary identity (day/day_start) is carried over for the chips.
    expect(combined.day).toBe('2026-02-26')
  })

  it('recomputes physiology min/max across bundles, ignoring nulls', () => {
    const prev = bundle({ day: '2026-02-25', hr: { min: 45, max: 130 }, hrv: { min: 20, max: 80 } })
    const cur = bundle({ day: '2026-02-26', hr: { min: 50, max: 110 }, hrv: { min: null, max: 90 } })
    const combined = combineBundles([prev, cur], cur)
    expect(combined.summary.physiology.hr.min).toBe(45)
    expect(combined.summary.physiology.hr.max).toBe(130)
    expect(combined.summary.physiology.hrv.min).toBe(20)
    expect(combined.summary.physiology.hrv.max).toBe(90)
  })
})
