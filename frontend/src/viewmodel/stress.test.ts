import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { buildStressIntervals, STRESS_COLORS } from './stress'

const DAY_START = '2026-02-26T04:00:00'

function bundle(samples: { timestamp: string; zone: string }[]): BundleResponse {
  return {
    day_start: DAY_START,
    timeseries: { stress_samples: samples.map((s) => ({ ...s, source: 'oura_screenshot' })) },
  } as unknown as BundleResponse
}

describe('buildStressIntervals', () => {
  it('merges contiguous same-zone samples into one band', () => {
    const b = bundle([
      { timestamp: '2026-02-26T04:00:00', zone: 'relaxed' }, // t=0
      { timestamp: '2026-02-26T04:30:00', zone: 'relaxed' }, // t=30
      { timestamp: '2026-02-26T05:00:00', zone: 'engaged' }, // t=60
    ])
    const out = buildStressIntervals(b)
    expect(out).toEqual([
      { start: 0, end: 60, zone: 'relaxed', color: STRESS_COLORS.relaxed },
      { start: 60, end: 90, zone: 'engaged', color: STRESS_COLORS.engaged },
    ])
  })

  it('does not bridge a gap wider than the sample spacing', () => {
    const b = bundle([
      { timestamp: '2026-02-26T04:00:00', zone: 'restored' }, // t=0
      { timestamp: '2026-02-26T04:30:00', zone: 'restored' }, // t=30
      { timestamp: '2026-02-26T05:00:00', zone: 'restored' }, // t=60
      { timestamp: '2026-02-26T08:00:00', zone: 'restored' }, // t=240 (big gap)
    ])
    const out = buildStressIntervals(b)
    // Median spacing is 30, so the run before the gap covers [0,90] (last band
    // extends one span past t=60) and the far sample is its own [240,270].
    expect(out).toEqual([
      { start: 0, end: 90, zone: 'restored', color: STRESS_COLORS.restored },
      { start: 240, end: 270, zone: 'restored', color: STRESS_COLORS.restored },
    ])
  })

  it('skips unknown zones', () => {
    const b = bundle([{ timestamp: '2026-02-26T04:00:00', zone: 'mystery' }])
    expect(buildStressIntervals(b)).toEqual([])
  })
})
