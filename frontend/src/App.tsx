import { useEffect, useState } from 'react'
import { useDays, useBundle, usePrefetchBundles } from './api/queries'
import { useDayNavigation } from './hooks/useDayNavigation'
import { useKeyboardNav } from './hooks/useKeyboardNav'
import { DayHeader } from './components/DayHeader'
import { SummaryChips } from './components/SummaryChips'
import { DayTimeline } from './chart/DayTimeline'
import type { TimelineEvent } from './viewmodel/events'
import './App.css'

const NOOP = () => {}

// Day view = header + summary chips + multi-lane day chart. Clicking an event
// zooms into it: the header and chips are hidden so the chart fills the page.
// Zoom selection lives here (App) so it can hide those panels.
export default function App() {
  const { data: days, isLoading: daysLoading, isError, error } = useDays()
  const nav = useDayNavigation(days)
  const { data: bundle, isLoading: bundleLoading } = useBundle(nav.day)

  const [selected, setSelected] = useState<TimelineEvent | null>(null)
  // Changing the day exits zoom (reset state during render, per React docs).
  const [prevDay, setPrevDay] = useState(nav.day)
  if (prevDay !== nav.day) {
    setPrevDay(nav.day)
    setSelected(null)
  }
  const zoomed = selected != null

  // Arrow-key day nav is disabled while zoomed (the nav UI is hidden then).
  useKeyboardNav(zoomed ? NOOP : nav.goPrev, zoomed ? NOOP : nav.goNext)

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
      {!zoomed && (
        <>
          <DayHeader
            day={nav.day}
            hasPrev={nav.prevDay != null}
            hasNext={nav.nextDay != null}
            onPrev={nav.goPrev}
            onNext={nav.goNext}
          />
          <SummaryChips summary={bundle?.summary} isLoading={bundleLoading} />
        </>
      )}
      {bundle ? (
        <DayTimeline
          bundle={bundle}
          selected={selected}
          onSelect={setSelected}
          onExit={() => setSelected(null)}
        />
      ) : (
        <p className="chart-placeholder">{bundleLoading ? 'Loading chart…' : ''}</p>
      )}
    </main>
  )
}
