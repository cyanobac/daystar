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
  const aligned = new Date('2026-02-26T04:00:00') // 24h-aligned anchor (04:00)

  it('maps minute 0 to the anchor wall-clock', () => {
    expect(formatCircadianLabel(0, aligned)).toBe('04:00')
  })

  it('formats 3-hour ticks across the day', () => {
    expect(formatCircadianLabel(180, aligned)).toBe('07:00')
    expect(formatCircadianLabel(720, aligned)).toBe('16:00')
    expect(formatCircadianLabel(1200, aligned)).toBe('00:00')
  })

  it('wraps back to the anchor at the end of the day', () => {
    expect(formatCircadianLabel(1440, aligned)).toBe('04:00')
  })

  it('tracks a shifted anchor (offset / wide-mode centering)', () => {
    // -3h offset → anchor at 01:00, so minute 0 reads 01:00.
    expect(formatCircadianLabel(0, new Date('2026-02-26T01:00:00'))).toBe('01:00')
    // 48h-aligned → anchor at 16:00 the prior day; the day's 04:00 sits centered.
    const wide = new Date('2026-02-25T16:00:00')
    expect(formatCircadianLabel(0, wide)).toBe('16:00')
    expect(formatCircadianLabel(720, wide)).toBe('04:00')
  })
})
