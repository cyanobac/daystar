import { useEffect, useMemo, useState } from 'react'
import type { DayIndexEntry } from '../api/client'

export interface DayNavigation {
  /** The currently selected circadian day (YYYY-MM-DD), or null before load. */
  day: string | null
  /** The previous/next days *that have data*, or null at the ends. */
  prevDay: string | null
  nextDay: string | null
  goPrev: () => void
  goNext: () => void
  select: (day: string) => void
}

/**
 * Selection + prev/next over the ordered `/days` index. Because `/days` only
 * lists days with data, stepping by array index automatically lands on the next
 * day that has data. Defaults to the most recent day once the index loads.
 */
export function useDayNavigation(days: DayIndexEntry[] | undefined): DayNavigation {
  const [day, setDay] = useState<string | null>(null)

  // Pick the most recent day once the index arrives (and recover if the current
  // selection ever falls out of the list).
  useEffect(() => {
    if (!days || days.length === 0) return
    if (day == null || !days.some((d) => d.date === day)) {
      setDay(days[days.length - 1].date)
    }
  }, [days, day])

  const { prevDay, nextDay } = useMemo(() => {
    if (!days || day == null) return { prevDay: null, nextDay: null }
    const i = days.findIndex((d) => d.date === day)
    return {
      prevDay: i > 0 ? days[i - 1].date : null,
      nextDay: i >= 0 && i < days.length - 1 ? days[i + 1].date : null,
    }
  }, [days, day])

  return {
    day,
    prevDay,
    nextDay,
    goPrev: () => prevDay && setDay(prevDay),
    goNext: () => nextDay && setDay(nextDay),
    select: setDay,
  }
}
