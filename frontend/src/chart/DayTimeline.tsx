import { useEffect, useMemo, useState } from 'react'
import ReactECharts from 'echarts-for-react'
import type { BundleResponse } from '../api/client'
import { useTheme } from '../theme/themeContext'
import { buildTimelineEvents, type TimelineEvent } from '../viewmodel/events'
import { buildDayOption, CHART_HEIGHT } from './buildDayOption'
import { buildZoomOption } from './buildZoomOption'

/** The day timeline chart, with click-to-zoom into a single event. */
export function DayTimeline({ bundle }: { bundle: BundleResponse }) {
  const { theme } = useTheme()
  const events = useMemo(() => buildTimelineEvents(bundle), [bundle])
  const [selected, setSelected] = useState<TimelineEvent | null>(null)

  // Changing the day exits zoom (reset state during render, per React docs,
  // rather than in an effect).
  const [prevBundle, setPrevBundle] = useState(bundle)
  if (prevBundle !== bundle) {
    setPrevBundle(bundle)
    setSelected(null)
  }

  // Esc exits zoom while zoomed.
  useEffect(() => {
    if (!selected) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selected])

  const option = useMemo(
    () => (selected ? buildZoomOption(bundle, selected, theme) : buildDayOption(bundle, theme, events)),
    [bundle, selected, theme, events],
  )

  const onEvents = useMemo(
    () => ({
      click: (params: { seriesName?: string; dataIndex?: number }) => {
        if (selected) return // clicks are inert while zoomed
        if (params.seriesName === 'Events' && params.dataIndex != null) {
          setSelected(events[params.dataIndex] ?? null)
        }
      },
    }),
    [selected, events],
  )

  return (
    <div>
      {selected && (
        <div className="zoom-bar">
          <button onClick={() => setSelected(null)} aria-label="Back to day view">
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
          style={{ height: CHART_HEIGHT, width: '100%' }}
        />
      </div>
    </div>
  )
}
