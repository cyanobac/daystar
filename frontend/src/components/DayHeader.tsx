import { formatDayTitle } from '../viewmodel/format'

interface DayHeaderProps {
  day: string
  hasPrev: boolean
  hasNext: boolean
  onPrev: () => void
  onNext: () => void
}

/** Day title + prev/next navigation controls. */
export function DayHeader({ day, hasPrev, hasNext, onPrev, onNext }: DayHeaderProps) {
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
      </div>
    </header>
  )
}
