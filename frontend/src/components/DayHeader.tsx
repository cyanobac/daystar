import type { Summary } from '../api/client'
import { formatDayTitle, formatMinutes, titleCase } from '../viewmodel/format'

interface DayHeaderProps {
  day: string
  summary: Summary | undefined
  isLoading: boolean
  hasPrev: boolean
  hasNext: boolean
  onPrev: () => void
  onNext: () => void
}

/**
 * Day title + prev/next controls + a row of at-a-glance summary chips. The
 * chips read from the derived /summary block; "—" stands in while loading or
 * when a value is absent for the day.
 */
export function DayHeader({
  day,
  summary,
  isLoading,
  hasPrev,
  hasNext,
  onPrev,
  onNext,
}: DayHeaderProps) {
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

      <div className="chips" aria-busy={isLoading}>
        <Chip label="Sleep" value={formatMinutes(summary?.sleep.primary_minutes)} />
        <Chip label="Meditation" value={summary ? `${summary.sessions.count}` : '—'} />
        <Chip label="Workouts" value={summary ? `${summary.workouts.count}` : '—'} />
        <Chip label="Stress" value={titleCase(summary?.stress.dominant_zone)} />
      </div>
    </header>
  )
}

function Chip({ label, value }: { label: string; value: string }) {
  return (
    <div className="chip">
      <span className="chip-label">{label}</span>
      <span className="chip-value">{value}</span>
    </div>
  )
}
