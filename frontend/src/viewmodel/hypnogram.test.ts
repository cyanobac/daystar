import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import { buildHypnogram } from './hypnogram'

const DAY_START = '2026-02-26T04:00:00'
const anchor = new Date(DAY_START)

interface StagesInput {
  start: string
  interval_seconds?: number
  items: (number | null)[]
}

function bundle(sleeps: StagesInput[]): BundleResponse {
  return {
    day_start: DAY_START,
    sleep: {
      all: sleeps.map((s) => ({
        series: {
          stages: { start: s.start, interval_seconds: s.interval_seconds ?? 300, items: s.items },
        },
      })),
    },
  } as unknown as BundleResponse
}

describe('buildHypnogram', () => {
  it('expands stage codes to [circadian-minute, code] points', () => {
    // 05:00 = 60 min after the 04:00 anchor; 5-min epochs.
    const out = buildHypnogram(bundle([{ start: '2026-02-26T05:00:00', items: [1, 2, 3] }]), anchor)
    expect(out).toEqual([
      [60, 1],
      [65, 2],
      [70, 3],
    ])
  })

  it('skips null gap items without interpolating', () => {
    const out = buildHypnogram(bundle([{ start: '2026-02-26T05:00:00', items: [2, null, 2] }]), anchor)
    expect(out).toEqual([
      [60, 2],
      [70, 2],
    ])
  })

  it('breaks the line between separate sleep periods', () => {
    const out = buildHypnogram(
      bundle([
        { start: '2026-02-26T05:00:00', items: [1] }, // t=60
        { start: '2026-02-26T14:00:00', items: [4] }, // t=600 (a nap)
      ]),
      anchor,
    )
    expect(out).toEqual([
      [60, 1],
      [60.001, null], // break before the second period
      [600, 4],
    ])
  })

  it('returns nothing when no sleep carries a stages series', () => {
    expect(buildHypnogram(bundle([{ start: '2026-02-26T05:00:00', items: [] }]), anchor)).toEqual([])
  })
})
