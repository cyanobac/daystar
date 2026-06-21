import { useEffect, useMemo } from 'react'
// Use the ESM build (real `export default`); the CJS `lib/core` gets wrapped by
// Vite's dep optimizer so its default becomes the module object, not the class.
import ReactEChartsCore from 'echarts-for-react/esm/core'
import echarts from './echarts'
import type { BundleResponse, FoodEventDTO, NoteDTO, WorkSessionDTO } from '../api/client'
import type { ViewWindow } from '../state/viewWindow'
import { useElementHeight } from '../hooks/useElementSize'
import { useTheme } from '../theme/themeContext'
import {
  buildTimelineEvents,
  buildFoodMarkers,
  buildNoteMarkers,
  isZoomableKind,
  type TimelineEvent,
} from '../viewmodel/events'
import { buildDayOption, CHART_HEIGHT } from './buildDayOption'
import { buildZoomOption } from './buildZoomOption'

interface DayTimelineProps {
  bundle: BundleResponse
  /** the active view window (anchor + width); drives the x-axis and conversions */
  window: ViewWindow
  /** the zoomed-into event, or null for the full day view (owned by App) */
  selected: TimelineEvent | null
  onSelect: (event: TimelineEvent | null) => void
  onExit: () => void
  /** Click a Work bar → edit that work session. */
  onEditWork: (session: WorkSessionDTO) => void
  /** Click a Food/Coffee glyph → edit that food event. */
  onEditFood: (food: FoodEventDTO) => void
  /** Click a Note glyph → edit that note. */
  onEditNote: (note: NoteDTO) => void
}

/** The day timeline chart, with click-to-zoom into a single event. */
export function DayTimeline({
  bundle,
  window: viewWindow,
  selected,
  onSelect,
  onExit,
  onEditWork,
  onEditFood,
  onEditNote,
}: DayTimelineProps) {
  const { theme } = useTheme()
  // The chart fills its flex container; measure it and scale the lanes to fit.
  // Fall back to the baseline height until the first measure lands.
  const { ref: fillRef, height: measured } = useElementHeight<HTMLDivElement>()
  const chartHeight = measured || CHART_HEIGHT
  const events = useMemo(
    () => buildTimelineEvents(bundle, viewWindow.anchor, viewWindow.minutes),
    [bundle, viewWindow],
  )
  const markers = useMemo(
    () => buildFoodMarkers(bundle, viewWindow.anchor, viewWindow.minutes),
    [bundle, viewWindow],
  )
  const noteMarkers = useMemo(
    () => buildNoteMarkers(bundle, viewWindow.anchor, viewWindow.minutes),
    [bundle, viewWindow],
  )

  // Esc exits zoom while zoomed.
  useEffect(() => {
    if (!selected) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onExit()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selected, onExit])

  const option = useMemo(
    () =>
      selected
        ? buildZoomOption(bundle, selected, theme, viewWindow.anchor, chartHeight)
        : buildDayOption(bundle, theme, events, markers, noteMarkers, viewWindow, chartHeight),
    [bundle, selected, theme, events, markers, noteMarkers, viewWindow, chartHeight],
  )

  const onEvents = useMemo(
    () => ({
      click: (params: { seriesName?: string; dataIndex?: number }) => {
        if (selected) return // clicks are inert while zoomed
        if (params.seriesName === 'Events' && params.dataIndex != null) {
          const e = events[params.dataIndex]
          if (!e) return
          // Zoomable kinds zoom; a Work bar opens its editor.
          if (isZoomableKind(e.kind)) onSelect(e)
          else if (e.kind === 'work' && e.source) onEditWork(e.source)
        } else if (params.seriesName === 'Markers' && params.dataIndex != null) {
          // A Food/Coffee glyph opens its editor.
          const m = markers[params.dataIndex]
          if (m) onEditFood(m.event)
        } else if (params.seriesName === 'NoteMarkers' && params.dataIndex != null) {
          // A Note glyph opens its editor.
          const m = noteMarkers[params.dataIndex]
          if (m) onEditNote(m.note)
        }
      },
    }),
    [selected, onSelect, onEditWork, onEditFood, onEditNote, events, markers, noteMarkers],
  )

  return (
    <div className="day-timeline">
      {selected && (
        <div className="zoom-bar">
          <button onClick={onExit} aria-label="Back to day view">
            ← Back
          </button>
          <span className="zoom-title">
            {selected.detail.title} · {selected.startClock}–{selected.endClock}
          </span>
        </div>
      )}
      <div
        ref={fillRef}
        className="chart-card"
        style={{
          marginTop: selected ? 8 : 20,
          padding: '8px 12px',
          border: `1px solid ${theme.chart.containerBorder}`,
          borderRadius: 6,
          boxSizing: 'border-box',
        }}
      >
        <ReactEChartsCore
          echarts={echarts}
          option={option}
          notMerge
          onEvents={onEvents}
          // Explicit px (not '100%', which won't resolve against the flex card):
          // canvas height == the lane-scaling target, so all four lanes fit.
          style={{ height: chartHeight, width: '100%' }}
        />
      </div>
    </div>
  )
}
