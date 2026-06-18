import { describe, expect, it } from 'vitest'
import type { components } from '../api/types.gen'
import { sleepDetail, sessionDetail, workoutDetail } from './eventDetails'

type SleepDTO = components['schemas']['SleepDTO']
type SessionDTO = components['schemas']['SessionDTO']
type WorkoutDTO = components['schemas']['WorkoutDTO']

const row = (d: { rows: { label: string; value: string }[] }, label: string) =>
  d.rows.find((r) => r.label === label)?.value

describe('sleepDetail', () => {
  const s = {
    session_type: 'long_sleep',
    start: '2026-02-26T06:28:29',
    end: '2026-02-26T15:22:47',
    durations: { in_bed_seconds: 32058, sleep_seconds: 25710, deep_seconds: 960 },
    metrics: { efficiency: 80, avg_hr: 66, avg_hrv: 18, lowest_hr: 58 },
  } as unknown as SleepDTO

  it('titles from session_type and renders durations as HH:MM', () => {
    const d = sleepDetail(s)
    expect(d.title).toBe('Long Sleep')
    expect(row(d, 'Time')).toBe('06:28–15:22')
    expect(row(d, 'In bed')).toBe('08:54') // 32058s = 8h54m
    expect(row(d, 'Asleep')).toBe('07:09') // 25710s = 7h08.5m -> 07:09
    expect(row(d, 'Deep')).toBe('00:16')
    expect(row(d, 'Efficiency')).toBe('80%')
    expect(row(d, 'Avg HRV')).toBe('18 ms')
  })

  it('omits rows for absent fields', () => {
    const bare = { start: '2026-02-26T06:00:00', end: '2026-02-26T07:00:00' } as unknown as SleepDTO
    const d = sleepDetail(bare)
    expect(d.title).toBe('Sleep')
    expect(row(d, 'In bed')).toBeUndefined()
    expect(row(d, 'Avg HR')).toBeUndefined()
  })
})

describe('sessionDetail', () => {
  it('computes duration from start/end and shows mood', () => {
    const s = {
      type: 'meditation',
      start: '2026-02-26T14:52:46',
      end: '2026-02-26T15:22:48',
      mood: 'same',
      metrics: { avg_hr: 60 },
    } as unknown as SessionDTO
    const d = sessionDetail(s)
    expect(d.title).toBe('Meditation')
    expect(row(d, 'Duration')).toBe('00:30') // ~30 min
    expect(row(d, 'Mood')).toBe('Same')
    expect(row(d, 'Avg HR')).toBe('60 bpm')
  })
})

describe('workoutDetail', () => {
  it('formats distance and pace', () => {
    const w = {
      type: 'running',
      start: '2026-02-26T06:00:00',
      end: '2026-02-26T06:45:00',
      distance_mi: 4.2,
      pace_min_per_mile: 9.5,
      metrics: { avg_hr: 150 },
    } as unknown as WorkoutDTO
    const d = workoutDetail(w)
    expect(d.title).toBe('Running')
    expect(row(d, 'Duration')).toBe('00:45')
    expect(row(d, 'Distance')).toBe('4.20 mi')
    expect(row(d, 'Pace')).toBe('9:30 /mi')
    expect(row(d, 'Avg HR')).toBe('150 bpm')
  })
})
