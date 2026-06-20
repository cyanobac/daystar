import { useEffect, useMemo, useState } from 'react'
import { useDays, useBundleWindow, usePrefetchBundles } from './api/queries'
import type { BundleResponse } from './api/client'
import { useDayNavigation } from './hooks/useDayNavigation'
import { useKeyboardNav } from './hooks/useKeyboardNav'
import { DayHeader } from './components/DayHeader'
import { SummaryChips } from './components/SummaryChips'
import { FoodsEntry } from './components/FoodsEntry'
import { WorkEntry } from './components/WorkEntry'
import { NotesEntry } from './components/NotesEntry'
import { DayTimeline } from './chart/DayTimeline'
import type { TimelineEvent } from './viewmodel/events'
import { combineBundles } from './viewmodel/combineBundles'
import {
  clampOffsetHours,
  effectiveAnchor,
  windowDates,
  windowMinutes,
  type ViewMode,
  type ViewWindow,
} from './state/viewWindow'
import './App.css'

const NOOP = () => {}
const VIEWMODE_KEY = 'daystar-viewmode'

/** Default 24h; a saved choice (localStorage) wins, mirroring the theme. */
function initialViewMode(): ViewMode {
  if (typeof localStorage !== 'undefined') {
    const saved = localStorage.getItem(VIEWMODE_KEY)
    if (saved === '24h' || saved === '36h' || saved === '48h') return saved
  }
  return '24h'
}

// Day view = header + summary chips + multi-lane day chart. The window can widen
// (24/36/48h, centered on the selected day) and slide earlier/later (±offset);
// such windows span 2–4 circadian days, fetched in parallel and merged. Clicking
// an event zooms into it: the header and chips are hidden so the chart fills the
// page. Zoom + window state live here (App) so it can hide those panels.
export default function App() {
  const { data: days, isLoading: daysLoading, isError, error } = useDays()
  const nav = useDayNavigation(days)

  const [viewMode, setViewMode] = useState<ViewMode>(initialViewMode)
  const [offsetHours, setOffsetHours] = useState(0)
  const [selected, setSelected] = useState<TimelineEvent | null>(null)
  const [showFoodsEntry, setShowFoodsEntry] = useState(false)
  const [showWorkEntry, setShowWorkEntry] = useState(false)
  const [showNotesEntry, setShowNotesEntry] = useState(false)

  // Persist the view mode across sessions (like the theme).
  useEffect(() => {
    localStorage.setItem(VIEWMODE_KEY, viewMode)
  }, [viewMode])

  // Changing the day exits zoom and re-aligns the offset (reset during render).
  const [prevDay, setPrevDay] = useState(nav.day)
  if (prevDay !== nav.day) {
    setPrevDay(nav.day)
    setSelected(null)
    setOffsetHours(0)
  }
  const zoomed = selected != null

  // The circadian dates the window spans, intersected with the days that exist
  // (so gap days are skipped and never 404). The common 24h/offset-0 case is just
  // [nav.day], keeping behavior + caching identical to the old single-day fetch.
  const daySet = useMemo(() => new Set((days ?? []).map((d) => d.date)), [days])
  const dates = useMemo(
    () => (nav.day ? windowDates(nav.day, viewMode, offsetHours).filter((d) => daySet.has(d)) : []),
    [nav.day, viewMode, offsetHours, daySet],
  )
  const results = useBundleWindow(dates)

  const bundleByDay = useMemo(() => {
    const m = new Map<string, BundleResponse>()
    results.forEach((r, i) => {
      if (r.data) m.set(dates[i], r.data)
    })
    return m
  }, [results, dates])
  const primary = nav.day ? (bundleByDay.get(nav.day) ?? null) : null

  // Merge the loaded window bundles into one synthetic bundle for the builders.
  // Memoized on a stable signature so it (and the chart option) don't rebuild on
  // unrelated re-renders (theme toggle, hover).
  const signature = dates.map((d, i) => `${d}:${results[i]?.dataUpdatedAt ?? 0}`).join('|')
  const combined = useMemo(
    () => {
      if (!primary) return null
      const loaded = dates
        .map((d) => bundleByDay.get(d))
        .filter((b): b is BundleResponse => b != null)
      return combineBundles(loaded, primary)
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- signature captures dates + load state
    [signature],
  )

  const window = useMemo<ViewWindow | null>(
    () =>
      nav.day
        ? {
            anchor: effectiveAnchor(`${nav.day}T04:00:00`, viewMode, offsetHours),
            minutes: windowMinutes(viewMode),
          }
        : null,
    [nav.day, viewMode, offsetHours],
  )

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
  if (!nav.day || !window) return <main className="app">Loading…</main>

  // Full-screen entry swaps (mirror the zoom swap): replace the day view.
  if (showFoodsEntry) {
    return (
      <main className="app">
        <FoodsEntry onClose={() => setShowFoodsEntry(false)} />
      </main>
    )
  }
  if (showWorkEntry) {
    return (
      <main className="app">
        <WorkEntry onClose={() => setShowWorkEntry(false)} />
      </main>
    )
  }
  if (showNotesEntry) {
    return (
      <main className="app">
        <NotesEntry onClose={() => setShowNotesEntry(false)} />
      </main>
    )
  }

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
            viewMode={viewMode}
            offsetHours={offsetHours}
            onSetViewMode={setViewMode}
            onOffset={(delta) => setOffsetHours((h) => clampOffsetHours(h + delta))}
            onResetOffset={() => setOffsetHours(0)}
          />
          <div className="chips-row">
            <SummaryChips summary={primary?.summary} isLoading={primary == null} />
            <button className="entry-btn" onClick={() => setShowFoodsEntry(true)}>
              + Foods
            </button>
            <button className="entry-btn" onClick={() => setShowWorkEntry(true)}>
              + Work
            </button>
            <button className="entry-btn" onClick={() => setShowNotesEntry(true)}>
              + Note
            </button>
          </div>
        </>
      )}
      {combined ? (
        <DayTimeline
          bundle={combined}
          window={window}
          selected={selected}
          onSelect={setSelected}
          onExit={() => setSelected(null)}
        />
      ) : (
        <p className="chart-placeholder">Loading chart…</p>
      )}
    </main>
  )
}
