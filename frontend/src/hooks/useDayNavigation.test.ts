import { describe, expect, it } from 'vitest'
import { circadianToday, clampToToday, shiftDay } from './useDayNavigation'

describe('circadianToday', () => {
  it('returns the calendar date when at/after 04:00', () => {
    expect(circadianToday(new Date(2026, 1, 26, 4, 0))).toBe('2026-02-26')
    expect(circadianToday(new Date(2026, 1, 26, 23, 59))).toBe('2026-02-26')
  })

  it('rolls back to the previous day before 04:00', () => {
    expect(circadianToday(new Date(2026, 1, 26, 3, 59))).toBe('2026-02-25')
    expect(circadianToday(new Date(2026, 1, 1, 0, 30))).toBe('2026-01-31')
  })
})

describe('shiftDay', () => {
  it('steps by whole days', () => {
    expect(shiftDay('2026-02-26', -1)).toBe('2026-02-25')
    expect(shiftDay('2026-02-26', 1)).toBe('2026-02-27')
  })

  it('handles month and year rollover', () => {
    expect(shiftDay('2026-03-01', -1)).toBe('2026-02-28')
    expect(shiftDay('2026-12-31', 1)).toBe('2027-01-01')
  })
})

describe('clampToToday', () => {
  it('caps days past today at today', () => {
    expect(clampToToday('2026-02-28', '2026-02-26')).toBe('2026-02-26')
  })

  it('leaves today and past days unchanged', () => {
    expect(clampToToday('2026-02-26', '2026-02-26')).toBe('2026-02-26')
    expect(clampToToday('2026-02-20', '2026-02-26')).toBe('2026-02-20')
  })
})
