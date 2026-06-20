import { useState } from 'react'

export interface DayNavigation {
  /** The currently selected circadian day (YYYY-MM-DD). Defaults to today. */
  day: string
  /** The previous calendar day (always available). */
  prevDay: string
  /** The next calendar day, or null when `day` is today (clamped to no future). */
  nextDay: string | null
  goPrev: () => void
  goNext: () => void
  select: (day: string) => void
}

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function toISO(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/**
 * The circadian day `now` falls in. The circadian day runs 04:00→04:00, so any
 * wall-clock time before 04:00 still belongs to the previous calendar day.
 */
export function circadianToday(now: Date = new Date()): string {
  const d = new Date(now)
  if (d.getHours() < 4) d.setDate(d.getDate() - 1)
  return toISO(d)
}

/** Shift an ISO day string by whole calendar days (handles month/year rollover). */
export function shiftDay(day: string, delta: number): string {
  const [y, m, d] = day.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  dt.setDate(dt.getDate() + delta)
  return toISO(dt)
}

/** Never allow a day past today's circadian day. */
export function clampToToday(day: string, today: string): string {
  return day > today ? today : day
}

/**
 * Free-form calendar navigation: defaults to today, steps by ±1 calendar day,
 * and lets the header date picker jump to any past day. Unlike the old
 * index-over-`/days` scheme, this is no longer gated to days that already have
 * data — landing on a data-less day triggers an on-demand fetch (see App). The
 * future is clamped: `nextDay` is null on today and `select` can't go past it.
 */
export function useDayNavigation(): DayNavigation {
  const today = circadianToday()
  const [selected, setSelected] = useState<string>(today)

  const day = clampToToday(selected, today)
  const prevDay = shiftDay(day, -1)
  const nextDay = day >= today ? null : shiftDay(day, 1)

  return {
    day,
    prevDay,
    nextDay,
    goPrev: () => setSelected(prevDay),
    goNext: () => {
      if (nextDay) setSelected(nextDay)
    },
    select: (d: string) => setSelected(clampToToday(d, today)),
  }
}
