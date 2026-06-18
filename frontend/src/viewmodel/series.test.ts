import { describe, expect, it } from 'vitest'
import type { BundleResponse } from '../api/client'
import type { components } from '../api/types.gen'
import { buildMergedHr, buildMergedHrv, expandSeries } from './series'

type Series = components['schemas']['Series']

const DAY_START = '2026-02-26T04:00:00'
const dayStart = new Date(DAY_START)

function series(startIso: string, intervalSec: number, items: (number | null)[], source: string): Series {
  return { start: startIso, interval_seconds: intervalSec, items, source }
}

// Minimal bundle carrying only the fields buildMergedHr reads.
function bundle(opts: {
  sleeps?: Series[]
  sessions?: Series[]
  workouts?: Series[]
  daily?: { timestamp: string; bpm: number }[]
}): BundleResponse {
  return {
    day_start: DAY_START,
    sleep: { all: (opts.sleeps ?? []).map((hr) => ({ series: { hr } })) },
    sessions: (opts.sessions ?? []).map((hr) => ({ series: { hr } })),
    workouts: (opts.workouts ?? []).map((hr) => ({ series: { hr } })),
    timeseries: {
      daily_hr_samples: (opts.daily ?? []).map((d) => ({ ...d, source: 'apple_daily' })),
    },
  } as unknown as BundleResponse
}

describe('expandSeries', () => {
  it('places points at start + i*interval and skips null gaps', () => {
    const s = series('2026-02-26T05:00:00', 300, [60, null, 62], 'oura_sleep')
    expect(expandSeries(s, dayStart)).toEqual([
      { t: 60, value: 60 },
      { t: 70, value: 62 },
    ])
  })

  it('returns [] for a null series or a series with a null start', () => {
    expect(expandSeries(null, dayStart)).toEqual([])
    const noStart: Series = { start: null, interval_seconds: 300, items: [60], source: 'oura_sleep' }
    expect(expandSeries(noStart, dayStart)).toEqual([])
  })
})

describe('buildMergedHr precedence', () => {
  it('drops a background point inside an event window, keeps it outside', () => {
    const b = bundle({
      sleeps: [series('2026-02-26T05:00:00', 300, [60, 61, 62], 'oura_sleep')], // t 60,65,70
      daily: [
        { timestamp: '2026-02-26T05:05:00', bpm: 99 }, // t=65, inside sleep -> dropped
        { timestamp: '2026-02-26T10:00:00', bpm: 80 }, // t=360, outside -> kept
      ],
    })
    const data = buildMergedHr(b, dayStart)
    const values = data.filter(([, v]) => v != null).map(([t, v]) => `${t}:${v}`)
    expect(values).toContain('65:61') // sleep won at t=65
    expect(values).toContain('360:80') // background kept where uncovered
    expect(values).not.toContain('65:99') // background point was masked
  })

  it('lets a higher-resolution session override a sleep at the same time', () => {
    const b = bundle({
      sleeps: [series('2026-02-26T05:00:00', 300, [60, 61, 62], 'oura_sleep')], // t 60,65,70
      sessions: [series('2026-02-26T05:05:00', 60, [70], 'oura_session')], // t=65, priority 3
    })
    const data = buildMergedHr(b, dayStart)
    const atT65 = data.filter(([t, v]) => t === 65 && v != null).map(([, v]) => v)
    expect(atT65).toEqual([70]) // session value, not the sleep's 61
  })

  it('lets a session override a sleep on the HRV lane too', () => {
    const b = {
      day_start: DAY_START,
      sleep: { all: [{ series: { hrv: series('2026-02-26T05:00:00', 300, [40, 41, 42], 'oura_sleep') } }] },
      sessions: [{ series: { hrv: series('2026-02-26T05:05:00', 60, [55], 'oura_session') } }], // t=65
      workouts: [],
      timeseries: { daily_hr_samples: [] },
    } as unknown as BundleResponse
    const data = buildMergedHrv(b, dayStart)
    const atT65 = data.filter(([t, v]) => t === 65 && v != null).map(([, v]) => v)
    expect(atT65).toEqual([55]) // session HRV won over the sleep's 41
  })

  it('inserts a gap break between far-apart points', () => {
    const b = bundle({
      daily: [
        { timestamp: '2026-02-26T05:00:00', bpm: 70 }, // t=60
        { timestamp: '2026-02-26T09:00:00', bpm: 75 }, // t=300, big gap
      ],
    })
    const data = buildMergedHr(b, dayStart)
    expect(data.some(([, v]) => v == null)).toBe(true)
  })
})
