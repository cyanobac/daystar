import { formatDayTitle } from '../viewmodel/format'
import { useTheme } from '../theme/themeContext'

interface DayHeaderProps {
  day: string
  hasPrev: boolean
  hasNext: boolean
  onPrev: () => void
  onNext: () => void
}

/** Day title + prev/next navigation controls + light/dark toggle. */
export function DayHeader({ day, hasPrev, hasNext, onPrev, onNext }: DayHeaderProps) {
  const { mode, toggle } = useTheme()
  return (
    <header className="day-header">
      <div className="day-nav">
        <button onClick={onPrev} disabled={!hasPrev} aria-label="Previous day">
          ←
        </button>
        <h1>{formatDayTitle(day)}</h1>
        <button onClick={onNext} disabled={!hasNext} aria-label="Next day">
          →
        </button>
        <button
          className="theme-toggle"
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
