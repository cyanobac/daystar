import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  useDays,
  useBundleWindow,
  usePrefetchBundles,
  useEnsureDay,
  useEnsureStatus,
} from './api/queries'
import type { BundleResponse, FoodEventDTO, NoteDTO, WorkSessionDTO } from './api/client'
import { circadianToday, useDayNavigation } from './hooks/useDayNavigation'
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
  const nav = useDayNavigation()
  const today = circadianToday()

  // On-demand fetch: when we land on a day that's missing one or more sources we
  // trigger a background assemble+import, then poll until it settles (the status
  // hook invalidates the day index + bundles on completion). Auto-fetch fires at
  // most once per day per session; the header Refresh button forces a re-fetch.
  const ensureMutation = useEnsureDay()
  const [ensuringDay, setEnsuringDay] = useState<string | null>(null)
  const ensureStatus = useEnsureStatus(ensuringDay, ensuringDay != null)
  const attemptedRef = useRef<Set<string>>(new Set())

  const [viewMode, setViewMode] = useState<ViewMode>(initialViewMode)
  const [offsetHours, setOffsetHours] = useState(0)
  const [selected, setSelected] = useState<TimelineEvent | null>(null)
  const [showFoodsEntry, setShowFoodsEntry] = useState(false)
  const [showWorkEntry, setShowWorkEntry] = useState(false)
  const [showNotesEntry, setShowNotesEntry] = useState(false)
  // The record to pre-load when an entry screen is opened from a day-view click
  // (null = add mode, e.g. opened from the + buttons).
  const [foodsEdit, setFoodsEdit] = useState<FoodEventDTO | null>(null)
  const [workEdit, setWorkEdit] = useState<WorkSessionDTO | null>(null)
  const [noteEdit, setNoteEdit] = useState<NoteDTO | null>(null)

  const openFoods = (edit: FoodEventDTO | null) => {
    setFoodsEdit(edit)
    setShowFoodsEntry(true)
  }
  const openWork = (edit: WorkSessionDTO | null) => {
    setWorkEdit(edit)
    setShowWorkEntry(true)
  }
  const openNotes = (edit: NoteDTO | null) => {
    setNoteEdit(edit)
    setShowNotesEntry(true)
  }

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

  // The circadian dates the window spans. The bundle endpoint builds on demand
  // and returns an empty bundle (never 404) for a day with no data, so we no
  // longer filter to days-that-exist — landing on a data-less day shows an empty
  // view and triggers the on-demand fetch below. The common 24h/offset-0 case is
  // just [nav.day].
  const dates = useMemo(
    () => windowDates(nav.day, viewMode, offsetHours),
    [nav.day, viewMode, offsetHours],
  )
  const results = useBundleWindow(dates)

  const bundleByDay = useMemo(() => {
    const m = new Map<string, BundleResponse>()
    results.forEach((r, i) => {
      if (r.data) m.set(dates[i], r.data)
    })
    return m
  }, [results, dates])
  const primary = bundleByDay.get(nav.day) ?? null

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

  const window = useMemo<ViewWindow>(
    () => ({
      anchor: effectiveAnchor(`${nav.day}T04:00:00`, viewMode, offsetHours),
      minutes: windowMinutes(viewMode),
    }),
    [nav.day, viewMode, offsetHours],
  )

  // Auto-fetch missing sources for the day we just landed on (once per session).
  useEffect(() => {
    if (!days) return
    const d = nav.day
    const entry = days.find((e) => e.date === d)
    const complete =
      !!entry && entry.sources.oura && entry.sources.apple && entry.sources.stress
    if (!complete && !attemptedRef.current.has(d)) {
      attemptedRef.current.add(d)
      setEnsuringDay(d)
      ensureMutation.mutate({ day: d })
    }
    // ensureMutation is stable (TanStack); re-running only on day/index change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days, nav.day])

  // Refresh button: force a re-fetch of all three sources for the current day.
  const handleRefresh = useCallback(() => {
    const d = nav.day
    attemptedRef.current.add(d)
    setEnsuringDay(d)
    ensureMutation.mutate({ day: d, force: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nav.day])

  const fetching =
    ensuringDay === nav.day &&
    (ensureMutation.isPending || ensureStatus.data?.status === 'running')
  const fetchError =
    ensuringDay === nav.day && ensureStatus.data?.status === 'error'
      ? (ensureStatus.data?.error ?? 'fetch failed')
      : null

  // Arrow-key day nav is disabled while zoomed (the nav UI is hidden then).
  useKeyboardNav(zoomed ? NOOP : nav.goPrev, zoomed ? NOOP : nav.goNext)

  // Prefetch the neighbors so arrow-key nav feels instant.
  const prefetch = usePrefetchBundles()
  useEffect(() => {
    prefetch([nav.prevDay, nav.nextDay])
  }, [prefetch, nav.prevDay, nav.nextDay])

  if (daysLoading) return <main className="app">Loading…</main>
  if (isError) return <main className="app error">Failed to load /days: {String(error)}</main>

  // Full-screen entry swaps (mirror the zoom swap): replace the day view.
  if (showFoodsEntry) {
    return (
      <main className="app">
        <FoodsEntry
          initialEdit={foodsEdit}
          onClose={() => {
            setShowFoodsEntry(false)
            setFoodsEdit(null)
          }}
        />
      </main>
    )
  }
  if (showWorkEntry) {
    return (
      <main className="app">
        <WorkEntry
          initialEdit={workEdit}
          onClose={() => {
            setShowWorkEntry(false)
            setWorkEdit(null)
          }}
        />
      </main>
    )
  }
  if (showNotesEntry) {
    return (
      <main className="app">
        <NotesEntry
          initialEdit={noteEdit}
          onClose={() => {
            setShowNotesEntry(false)
            setNoteEdit(null)
          }}
        />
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
            today={today}
            onSelectDate={nav.select}
            onRefresh={handleRefresh}
            fetching={fetching}
            viewMode={viewMode}
            offsetHours={offsetHours}
            onSetViewMode={setViewMode}
            onOffset={(delta) => setOffsetHours((h) => clampOffsetHours(h + delta))}
            onResetOffset={() => setOffsetHours(0)}
          />
          <div className="chips-row">
            <SummaryChips
              summary={primary?.summary}
              notes={primary?.notes ?? []}
              isLoading={primary == null}
              onEditNote={(note) => openNotes(note)}
            />
            {fetching && <span className="fetch-status">Fetching data…</span>}
            {fetchError && <span className="fetch-status error">Fetch failed: {fetchError}</span>}
            <button className="entry-btn" onClick={() => openFoods(null)}>
              + Foods
            </button>
            <button className="entry-btn" onClick={() => openWork(null)}>
              + Work
            </button>
            <button className="entry-btn" onClick={() => openNotes(null)}>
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
          onEditWork={(session) => openWork(session)}
          onEditFood={(food) => openFoods(food)}
        />
      ) : (
        <p className="chart-placeholder">Loading chart…</p>
      )}
    </main>
  )
}
