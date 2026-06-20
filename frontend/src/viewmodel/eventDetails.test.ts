import { describe, expect, it } from 'vitest'
import type { components } from '../api/types.gen'
import {
  sleepDetail,
  sessionDetail,
  workoutDetail,
  workDetail,
  foodGroupDetail,
  type FoodMember,
} from './eventDetails'

type SleepDTO = components['schemas']['SleepDTO']
type SessionDTO = components['schemas']['SessionDTO']
type WorkoutDTO = components['schemas']['WorkoutDTO']
type WorkSessionDTO = components['schemas']['WorkSessionDTO']
type FoodEventDTO = components['schemas']['FoodEventDTO']

const food = (o: Partial<FoodEventDTO> & { name?: string; score?: number }): FoodEventDTO =>
  ({
    start: o.start,
    qty: o.qty,
    details: o.details,
    food: { name: o.name, score: o.score },
  }) as unknown as FoodEventDTO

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

describe('workDetail', () => {
  it('titles from work_type, shows duration and details', () => {
    const w = {
      start: '2026-02-26T09:00:00',
      end: '2026-02-26T11:30:00',
      details: 'shipped X',
      work_type: { name: 'daystar' },
    } as unknown as WorkSessionDTO
    const d = workDetail(w)
    expect(d.title).toBe('Daystar')
    expect(row(d, 'Time')).toBe('09:00–11:30')
    expect(row(d, 'Duration')).toBe('02:30')
    expect(row(d, 'Details')).toBe('shipped X')
  })

  it('marks an open session (null end) with "…" and no duration', () => {
    const w = { start: '2026-02-26T09:00:00', end: null, work_type: {} } as unknown as WorkSessionDTO
    const d = workDetail(w)
    expect(d.title).toBe('Work')
    expect(row(d, 'Time')).toBe('09:00–…')
    expect(row(d, 'Duration')).toBeUndefined()
  })
})

describe('foodGroupDetail', () => {
  it('titles a mixed group and lists each item with qty/score/details', () => {
    const members: FoodMember[] = [
      { kind: 'coffee', event: food({ start: '2026-02-26T08:00:00', name: 'Coffee', score: 1 }) },
      {
        kind: 'food',
        event: food({ start: '2026-02-26T08:05:00', name: 'Eggs', qty: 2, score: -1, details: 'scrambled' }),
      },
    ]
    const d = foodGroupDetail(members)
    expect(d.title).toBe('Food & Coffee')
    expect(row(d, '08:00')).toBe('Coffee · score +1')
    expect(row(d, '08:05')).toBe('Eggs ×2 · score -1 — scrambled')
  })

  it('omits the score when absent', () => {
    const d = foodGroupDetail([{ kind: 'food', event: food({ start: '2026-02-26T08:00:00', name: 'Toast' }) }])
    expect(row(d, '08:00')).toBe('Toast')
  })

  it('titles coffee-only and food-only groups', () => {
    expect(foodGroupDetail([{ kind: 'coffee', event: food({ name: 'Coffee' }) }]).title).toBe('Coffee')
    expect(foodGroupDetail([{ kind: 'food', event: food({ name: 'Toast' }) }]).title).toBe('Food')
  })
})
