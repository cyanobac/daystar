import { useEffect } from 'react'
import { useDays, useBundle, usePrefetchBundles } from './api/queries'
import { useDayNavigation } from './hooks/useDayNavigation'
import { useKeyboardNav } from './hooks/useKeyboardNav'
import { DayHeader } from './components/DayHeader'
import { SummaryChips } from './components/SummaryChips'
import { DayTimeline } from './chart/DayTimeline'
import './App.css'

// M2: day view = header + HR lane. The full bundle for the selected day feeds
// both the header chips (bundle.summary) and the chart. Neighbors are prefetched
// for instant arrow-key navigation. HRV / Events / stress lanes arrive in M3+.
export default function App() {
  const { data: days, isLoading: daysLoading, isError, error } = useDays()
  const nav = useDayNavigation(days)
  const { data: bundle, isLoading: bundleLoading } = useBundle(nav.day)

  useKeyboardNav(nav.goPrev, nav.goNext)

  // Prefetch the neighbors so arrow-key nav feels instant.
  const prefetch = usePrefetchBundles()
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
        hasPrev={nav.prevDay != null}
        hasNext={nav.nextDay != null}
        onPrev={nav.goPrev}
        onNext={nav.goNext}
      />
      <SummaryChips summary={bundle?.summary} isLoading={bundleLoading} />
      {bundle ? (
        <DayTimeline bundle={bundle} />
      ) : (
        <p className="chart-placeholder">{bundleLoading ? 'Loading chart…' : ''}</p>
      )}
    </main>
  )
}
