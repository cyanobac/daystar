import { useEffect } from 'react'
import { useDays, useSummary, usePrefetchSummaries } from './api/queries'
import { useDayNavigation } from './hooks/useDayNavigation'
import { useKeyboardNav } from './hooks/useKeyboardNav'
import { DayHeader } from './components/DayHeader'
import './App.css'

// M1: day navigation + header. Defaults to the most recent day, steps across
// days that have data via the header buttons or left/right arrow keys, and shows
// at-a-glance summary chips. The HR/HRV/Events chart arrives in M2+.
export default function App() {
  const { data: days, isLoading: daysLoading, isError, error } = useDays()
  const nav = useDayNavigation(days)
  const { data: summary, isLoading: summaryLoading } = useSummary(nav.day)

  useKeyboardNav(nav.goPrev, nav.goNext)

  // Prefetch the neighbors so arrow-key nav feels instant.
  const prefetch = usePrefetchSummaries()
  useEffect(() => {
    prefetch([nav.prevDay, nav.nextDay])
  }, [prefetch, nav.prevDay, nav.nextDay])

  if (daysLoading) return <main className="app">Loading…</main>
  if (isError) return <main className="app error">Failed to load /days: {String(error)}</main>
  if (!days || days.length === 0) return <main className="app">No days with data.</main>
  if (!nav.day) return <main className="app">Loading…</main>

  return (
    <main className="app">
      <DayHeader
        day={nav.day}
        summary={summary}
        isLoading={summaryLoading}
        hasPrev={nav.prevDay != null}
        hasNext={nav.nextDay != null}
        onPrev={nav.goPrev}
        onNext={nav.goNext}
      />
    </main>
  )
}
