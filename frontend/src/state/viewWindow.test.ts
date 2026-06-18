import { describe, expect, it } from 'vitest'
import {
  centeringOffsetMin,
  clampOffsetHours,
  effectiveAnchor,
  windowDates,
  windowMinutes,
} from './viewWindow'

const DAY = '2026-02-26'
const DAY_START = `${DAY}T04:00:00`

describe('windowMinutes', () => {
  it('maps modes to widths', () => {
    expect(windowMinutes('24h')).toBe(1440)
    expect(windowMinutes('36h')).toBe(2160)
    expect(windowMinutes('48h')).toBe(2880)
  })
})

describe('centeringOffsetMin', () => {
  it('splits the extra width evenly before the day', () => {
    expect(centeringOffsetMin('24h')).toBe(0)
    expect(centeringOffsetMin('36h')).toBe(-360) // -6h
    expect(centeringOffsetMin('48h')).toBe(-720) // -12h
  })
})

describe('clampOffsetHours', () => {
  it('clamps to ±12', () => {
    expect(clampOffsetHours(15)).toBe(12)
    expect(clampOffsetHours(-15)).toBe(-12)
    expect(clampOffsetHours(6)).toBe(6)
  })
})

describe('effectiveAnchor', () => {
  it('24h / offset 0 is the day start', () => {
    expect(effectiveAnchor(DAY_START, '24h', 0).getTime()).toBe(new Date(DAY_START).getTime())
  })

  it('48h centers the day: anchor is 12h before 04:00', () => {
    const a = effectiveAnchor(DAY_START, '48h', 0)
    expect(a.getTime()).toBe(new Date(DAY_START).getTime() - 12 * 3600000)
  })

  it('applies the manual offset on top of centering', () => {
    const a = effectiveAnchor(DAY_START, '36h', -3)
    // -6h centering + -3h offset = -9h
    expect(a.getTime()).toBe(new Date(DAY_START).getTime() - 9 * 3600000)
  })
})

describe('windowDates', () => {
  it('24h / offset 0 needs only the selected day', () => {
    expect(windowDates(DAY, '24h', 0)).toEqual(['2026-02-26'])
  })

  it('a negative offset pulls in the previous day', () => {
    expect(windowDates(DAY, '24h', -3)).toEqual(['2026-02-25', '2026-02-26'])
  })

  it('48h / offset 0 spans the prior, selected, and next day', () => {
    expect(windowDates(DAY, '48h', 0)).toEqual(['2026-02-25', '2026-02-26', '2026-02-27'])
  })

  it('36h / offset 0 spans three days (centered)', () => {
    expect(windowDates(DAY, '36h', 0)).toEqual(['2026-02-25', '2026-02-26', '2026-02-27'])
  })
})
