import { useState } from 'react'
import { formatDayTitle } from '../viewmodel/format'
import { useTheme } from '../theme/themeContext'
import type { ViewMode } from '../state/viewWindow'

interface DayHeaderProps {
  day: string
  hasPrev: boolean
  hasNext: boolean
  onPrev: () => void
  onNext: () => void
  /** today's circadian day (YYYY-MM-DD) — the date picker's max */
  today: string
  /** jump to an arbitrary day picked from the header date control */
  onSelectDate: (day: string) => void
  /** force a re-fetch of this day's data */
  onRefresh: () => void
  /** an on-demand fetch is in flight for this day */
  fetching: boolean
  viewMode: ViewMode
  offsetHours: number
  onSetViewMode: (mode: ViewMode) => void
  /** apply a relative offset step (±3h); App clamps the result */
  onOffset: (deltaHours: number) => void
  onResetOffset: () => void
}

const VIEW_MODES: ViewMode[] = ['24h', '36h', '48h']

/** Format the active offset for display: 0 → "04:00", else "−3h" / "+6h". */
function offsetLabel(hours: number): string {
  if (hours === 0) return 'aligned'
  return `${hours > 0 ? '+' : '−'}${Math.abs(hours)}h`
}

/** Day title + prev/next nav + view-mode selector + anchor offset + theme toggle. */
export function DayHeader({
  day,
  hasPrev,
  hasNext,
  onPrev,
  onNext,
  today,
  onSelectDate,
  onRefresh,
  fetching,
  viewMode,
  offsetHours,
  onSetViewMode,
  onOffset,
  onResetOffset,
}: DayHeaderProps) {
  const { mode, toggle } = useTheme()
  const [picking, setPicking] = useState(false)
  return (
    <header className="day-header">
      <div className="header-row">
        <button className="nav-btn" onClick={onPrev} disabled={!hasPrev} aria-label="Previous day">
          ←
        </button>

        <button
          className="offset-btn"
          onClick={() => onOffset(-3)}
          disabled={offsetHours <= -12}
          aria-label="Shift window 3 hours earlier"
        >
          ◀ −3h
        </button>

        {picking ? (
          <input
            type="date"
            className="date-input"
            defaultValue={day}
            max={today}
            autoFocus
            onChange={(e) => {
              if (e.target.value) onSelectDate(e.target.value)
              setPicking(false)
            }}
            onBlur={() => setPicking(false)}
          />
        ) : (
          <button
            className="day-title"
            onClick={() => setPicking(true)}
            title="Pick a date"
            aria-label="Pick a date"
          >
            {formatDayTitle(day)}
          </button>
        )}

        <div className="seg" role="group" aria-label="View mode">
          {VIEW_MODES.map((m) => (
            <button
              key={m}
              className={m === viewMode ? 'seg-btn active' : 'seg-btn'}
              aria-pressed={m === viewMode}
              onClick={() => onSetViewMode(m)}
            >
              {m}
            </button>
          ))}
        </div>

        <button
          className="offset-value"
          onClick={onResetOffset}
          disabled={offsetHours === 0}
          title={offsetHours === 0 ? 'Anchored at 04:00' : 'Reset offset'}
        >
          {offsetLabel(offsetHours)}
        </button>

        <button
          className="offset-btn"
          onClick={() => onOffset(3)}
          disabled={offsetHours >= 12}
          aria-label="Shift window 3 hours later"
        >
          +3h ▶
        </button>

        <button className="nav-btn" onClick={onNext} disabled={!hasNext} aria-label="Next day">
          →
        </button>

        <button
          className={fetching ? 'nav-btn refreshing' : 'nav-btn'}
          onClick={onRefresh}
          disabled={fetching}
          aria-label="Refresh this day's data"
          title="Re-fetch this day's data"
        >
          ⟳
        </button>

        <button
          className="nav-btn theme-toggle"
          onClick={toggle}
          aria-label={mode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          title={mode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {mode === 'dark' ? '☀' : '☾'}
        </button>
      </div>
    </header>
  )
}
