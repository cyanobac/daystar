import type { Summary } from '../api/client'
import { formatHoursMinutes, titleCase } from '../viewmodel/format'
import { useTheme } from '../theme/themeContext'

/** A light wash of an accent over the current chip background (theme-adaptive). */
function tint(color: string, pct = 14): string {
  return `color-mix(in srgb, ${color} ${pct}%, var(--chip-bg))`
}

interface SummaryChipsProps {
  summary: Summary | undefined
  isLoading: boolean
}

/** "count (HH:MM)" total sleep across primary + naps + carryover; "0" if none. */
function sleepValue(s: Summary['sleep']): string {
  const count = (s.has_primary ? 1 : 0) + s.nap_count + s.carryover_count
  if (count === 0) return '0'
  const minutes = (s.primary_minutes ?? 0) + s.nap_minutes
  return `${count} (${formatHoursMinutes(minutes)})`
}

/** "count (HH:MM)"; "0" when there are none. */
function countWithTime(count: number, totalMinutes: number): string {
  return count === 0 ? '0' : `${count} (${formatHoursMinutes(totalMinutes)})`
}

/** "count (D.DD mi)"; "0" when there are none. */
function countWithMiles(count: number, miles: number): string {
  return count === 0 ? '0' : `${count} (${miles.toFixed(2)} mi)`
}

/**
 * At-a-glance summary chips. Event chips carry their bar color (light tint fill +
 * strong-color border) so they double as a legend for the events lane, and a
 * count + total (time, or distance for workouts). "—" stands in while loading.
 */
export function SummaryChips({ summary, isLoading }: SummaryChipsProps) {
  const { theme } = useTheme()
  return (
    <div className="chips" aria-busy={isLoading}>
      <Chip
        label="Sleep"
        value={summary ? sleepValue(summary.sleep) : '—'}
        accent={theme.event.sleep}
      />
      <Chip
        label="Meditation"
        value={summary ? countWithTime(summary.sessions.count, summary.sessions.total_minutes) : '—'}
        accent={theme.event.meditation}
      />
      <Chip
        label="Workouts"
        value={summary ? countWithMiles(summary.workouts.count, summary.workouts.total_distance_mi) : '—'}
        accent={theme.event.run}
      />
      {/* Stress is the background shading, not an event bar -> neutral chip. */}
      <Chip label="Stress" value={titleCase(summary?.stress.dominant_zone)} />
    </div>
  )
}

function Chip({ label, value, accent }: { label: string; value: string; accent?: string }) {
  const style = accent ? { background: tint(accent), border: `2px solid ${accent}` } : undefined
  return (
    <div className="chip" style={style}>
      <span className="chip-label">{label}</span>
      <span className="chip-value">{value}</span>
    </div>
  )
}
