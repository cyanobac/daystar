import { useState } from 'react'
import { formatDayTitle } from '../viewmodel/format'
import { useTheme } from '../theme/themeContext'
import type { ViewMode } from '../state/viewWindow'
import { MenuButton, type MenuItem } from './MenuButton'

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
  /** open the custom-data entry screens (the "Custom" menu) */
  onOpenFoods: () => void
  onOpenWork: () => void
  onOpenNote: () => void
}

const VIEW_MODES: ViewMode[] = ['24h', '36h', '48h']

/** Format the active offset for the compact reset: "+3h" / "−6h". */
function offsetLabel(hours: number): string {
  return `${hours > 0 ? '+' : '−'}${Math.abs(hours)}h`
}

/**
 * The single header control row. Left cluster: Date (+ picker), Prev, −3h, +3h,
 * Next, then the offset [reset] (shown only when offset ≠ 0, kept to the right of
 * Next so the −3h/+3h/Next buttons never shift). Right cluster: View Mode menu
 * (labelled with the active mode), Custom (entry) menu, Refresh, theme toggle.
 * Every control is the same 40px height.
 */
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
  onOpenFoods,
  onOpenWork,
  onOpenNote,
}: DayHeaderProps) {
  const { mode, toggle } = useTheme()
  const [picking, setPicking] = useState(false)

  const viewItems: MenuItem[] = VIEW_MODES.map((m) => ({
    key: m,
    label: m,
    active: m === viewMode,
    onSelect: () => onSetViewMode(m),
  }))
  const customItems: MenuItem[] = [
    { key: 'foods', label: '+ Foods', onSelect: onOpenFoods },
    { key: 'work', label: '+ Work', onSelect: onOpenWork },
    { key: 'note', label: '+ Note', onSelect: onOpenNote },
  ]

  return (
    <header className="day-header">
      <div className="header-row">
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

        <button className="nav-btn" onClick={onPrev} disabled={!hasPrev} aria-label="Previous day">
          ←
        </button>

        <button
          className="hbtn offset-btn"
          onClick={() => onOffset(-3)}
          disabled={offsetHours <= -12}
          aria-label="Shift window 3 hours earlier"
        >
          ◀ −3h
        </button>

        <button
          className="hbtn offset-btn"
          onClick={() => onOffset(3)}
          disabled={offsetHours >= 12}
          aria-label="Shift window 3 hours later"
        >
          +3h ▶
        </button>

        <button className="nav-btn" onClick={onNext} disabled={!hasNext} aria-label="Next day">
          →
        </button>

        {offsetHours !== 0 && (
          <button
            className="hbtn offset-reset"
            onClick={onResetOffset}
            title="Reset offset to 04:00"
            aria-label="Reset window offset"
          >
            ↺ {offsetLabel(offsetHours)}
          </button>
        )}

        <MenuButton
          className="header-spacer"
          label={viewMode}
          ariaLabel="View mode"
          items={viewItems}
        />

        <MenuButton label="Custom" ariaLabel="Add custom entry" items={customItems} />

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
