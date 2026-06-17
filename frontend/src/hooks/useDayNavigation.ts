import { useMemo, useState } from 'react'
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
 * day that has data. The effective day is *derived* during render: an explicit
 * selection if it's still in the list, otherwise the most recent day (so it
 * defaults sensibly and self-heals if the index changes).
 */
export function useDayNavigation(days: DayIndexEntry[] | undefined): DayNavigation {
  const [selected, setSelected] = useState<string | null>(null)

  const day = useMemo(() => {
    if (!days || days.length === 0) return null
    if (selected != null && days.some((d) => d.date === selected)) return selected
    return days[days.length - 1].date
  }, [days, selected])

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
    goPrev: () => prevDay && setSelected(prevDay),
    goNext: () => nextDay && setSelected(nextDay),
    select: setSelected,
  }
}
