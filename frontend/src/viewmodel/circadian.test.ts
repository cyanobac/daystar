import { describe, expect, it } from 'vitest'
import { formatCircadianLabel, toCircadianMinutes } from './circadian'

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
  it('maps minute 0 to the 04:00 anchor', () => {
    expect(formatCircadianLabel(0)).toBe('04:00')
  })

  it('formats 3-hour ticks across the day', () => {
    expect(formatCircadianLabel(180)).toBe('07:00')
    expect(formatCircadianLabel(720)).toBe('16:00')
    expect(formatCircadianLabel(1200)).toBe('00:00')
  })

  it('wraps back to 04:00 at the end of the day', () => {
    expect(formatCircadianLabel(1440)).toBe('04:00')
  })
})
