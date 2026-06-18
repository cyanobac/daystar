import { useEffect, useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import type { BundleResponse } from '../api/client'
import type { ViewWindow } from '../state/viewWindow'
import { useTheme } from '../theme/themeContext'
import { buildTimelineEvents, type TimelineEvent } from '../viewmodel/events'
import { buildDayOption, CHART_HEIGHT, ZOOM_CHART_HEIGHT } from './buildDayOption'
import { buildZoomOption } from './buildZoomOption'

interface DayTimelineProps {
  bundle: BundleResponse
  /** the active view window (anchor + width); drives the x-axis and conversions */
  window: ViewWindow
  /** the zoomed-into event, or null for the full day view (owned by App) */
  selected: TimelineEvent | null
  onSelect: (event: TimelineEvent | null) => void
  onExit: () => void
}

/** The day timeline chart, with click-to-zoom into a single event. */
export function DayTimeline({
  bundle,
  window: viewWindow,
  selected,
  onSelect,
  onExit,
}: DayTimelineProps) {
  const { theme } = useTheme()
  const events = useMemo(
    () => buildTimelineEvents(bundle, viewWindow.anchor, viewWindow.minutes),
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
        ? buildZoomOption(bundle, selected, theme, viewWindow.anchor)
        : buildDayOption(bundle, theme, events, viewWindow),
    [bundle, selected, theme, events, viewWindow],
  )

  const onEvents = useMemo(
    () => ({
      click: (params: { seriesName?: string; dataIndex?: number }) => {
        if (selected) return // clicks are inert while zoomed
        if (params.seriesName === 'Events' && params.dataIndex != null) {
          onSelect(events[params.dataIndex] ?? null)
        }
      },
    }),
    [selected, onSelect, events],
  )

  return (
    <div>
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
        style={{
          marginTop: selected ? 8 : 20,
          padding: '8px 12px',
          border: `1px solid ${theme.chart.containerBorder}`,
          borderRadius: 6,
          boxSizing: 'border-box',
        }}
      >
        <ReactECharts
          option={option}
          notMerge
          onEvents={onEvents}
          style={{ height: selected ? ZOOM_CHART_HEIGHT : CHART_HEIGHT, width: '100%' }}
        />
      </div>
    </div>
  )
}
