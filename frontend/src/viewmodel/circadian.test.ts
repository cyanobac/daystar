import { describe, expect, it } from 'vitest'
import {
  daySegments,
  formatCircadianLabel,
  formatDayLong,
  formatDayShort,
  midnightMinutes,
  toCircadianMinutes,
} from './circadian'

describe('toCircadianMinutes', () => {
  const dayStart = new Date('2026-02-26T04:00:00')

  it('is 0 at the 04:00 anchor', () => {
    expect(toCircadianMinutes('2026-02-26T04:00:00', dayStart)).toBe(0)
  })

  it('counts minutes forward within the day', () => {
    expect(toCircadianMinutes('2026-02-26T05:00:00', dayStart)).toBe(60)
    expect(toCircadianMinutes('2026-02-26T16:30:00', dayStart)).toBe(12.5 * 60)
  })

  it('handles the post-midnight tail of the circadian day', () => {
    // 03:00 the next calendar day = 23h into the circadian day.
    expect(toCircadianMinutes('2026-02-27T03:00:00', dayStart)).toBe(23 * 60)
  })
})

describe('formatCircadianLabel', () => {
  const aligned = new Date('2026-02-26T04:00:00') // 24h-aligned anchor (04:00)

  it('maps minute 0 to the anchor wall-clock in 12h form', () => {
    expect(formatCircadianLabel(0, aligned)).toBe('4 am')
  })

  it('formats on-the-hour ticks across the day (no minutes)', () => {
    expect(formatCircadianLabel(180, aligned)).toBe('7 am')
    expect(formatCircadianLabel(720, aligned)).toBe('4 pm')
    expect(formatCircadianLabel(1200, aligned)).toBe('12 am') // midnight
  })

  it('uses 12 pm for noon', () => {
    expect(formatCircadianLabel(480, aligned)).toBe('12 pm')
  })

  it('keeps minutes off the hour (crosshair tooltip)', () => {
    // 16:30 is 12.5h into the circadian day.
    expect(formatCircadianLabel(12.5 * 60, aligned)).toBe('4:30 pm')
  })

  it('wraps back to the anchor at the end of the day', () => {
    expect(formatCircadianLabel(1440, aligned)).toBe('4 am')
  })

  it('tracks a shifted anchor (offset / wide-mode centering)', () => {
    // -3h offset → anchor at 01:00, so minute 0 reads 1 am.
    expect(formatCircadianLabel(0, new Date('2026-02-26T01:00:00'))).toBe('1 am')
    // 48h-aligned → anchor at 16:00 the prior day; the day's 04:00 sits centered.
    const wide = new Date('2026-02-25T16:00:00')
    expect(formatCircadianLabel(0, wide)).toBe('4 pm')
    expect(formatCircadianLabel(720, wide)).toBe('4 am')
  })
})

describe('midnightMinutes', () => {
  it('finds the single interior midnight in a 24h (04:00-anchored) window', () => {
    // 04:00 → next 00:00 is 20h = 1200 min in; the 04:00 boundaries are excluded.
    expect(midnightMinutes(new Date('2026-02-26T04:00:00'), 1440)).toEqual([1200])
  })

  it('finds both midnights in a 48h window centered on the day (16:00 anchor)', () => {
    // anchor 16:00 prior day → midnights at +8h (480) and +32h (1920).
    expect(midnightMinutes(new Date('2026-02-25T16:00:00'), 2880)).toEqual([480, 1920])
  })

  it('excludes a midnight that lands exactly on an endpoint', () => {
    // anchor at midnight: min 0 (excluded) and min 1440 == max (excluded).
    expect(midnightMinutes(new Date('2026-02-26T00:00:00'), 1440)).toEqual([])
  })
})

describe('daySegments', () => {
  it('splits a 24h window into the two calendar days around midnight', () => {
    const segs = daySegments(new Date('2026-02-26T04:00:00'), 1440)
    expect(segs.map((s) => [s.startMin, s.endMin])).toEqual([
      [0, 1200],
      [1200, 1440],
    ])
    // First span sits on the 26th, the post-midnight tail on the 27th.
    expect(formatDayLong(segs[0].date)).toBe('Thu 2026-02-26')
    expect(formatDayLong(segs[1].date)).toBe('Fri 2026-02-27')
  })
})

describe('day label formatters', () => {
  const d = new Date('2026-05-29T10:00:00') // a Friday
  it('formats short and long day labels', () => {
    expect(formatDayShort(d)).toBe('Fri')
    expect(formatDayLong(d)).toBe('Fri 2026-05-29')
  })
})
