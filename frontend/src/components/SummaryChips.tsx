import type { components } from '../api/types.gen'
import type { Summary } from '../api/client'
import { formatHoursMinutes, titleCase } from '../viewmodel/format'
import { useTheme } from '../theme/themeContext'

type NoteDTO = components['schemas']['NoteDTO']

/** A light wash of an accent over the current chip background (theme-adaptive). */
function tint(color: string, pct = 14): string {
  return `color-mix(in srgb, ${color} ${pct}%, var(--chip-bg))`
}

interface SummaryChipsProps {
  summary: Summary | undefined
  notes: NoteDTO[]
  isLoading: boolean
  /** Click a note (the chip or a popover row) → edit that note. */
  onEditNote?: (note: NoteDTO) => void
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
export function SummaryChips({ summary, notes, isLoading, onEditNote }: SummaryChipsProps) {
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
      <Chip
        label="Work"
        value={summary ? countWithTime(summary.work.count, summary.work.total_minutes) : '—'}
        accent={theme.event.work}
      />
      <Chip
        label="Foods"
        value={summary ? String(summary.meals.count) : '—'}
        accent={theme.event.food}
      />
      <Chip
        label="Coffee"
        value={summary ? String(summary.coffee.count) : '—'}
        accent={theme.event.coffee}
      />
      <NotesChip
        count={summary ? summary.notes.count : null}
        notes={notes}
        accent={theme.note}
        onEditNote={onEditNote}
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

/**
 * Notes chip: hovering reveals a popover with every note's text for the day. Each
 * note row (and the chip body) is clickable to open that note for editing —
 * clicking the chip body edits the first/most-recent note.
 */
function NotesChip({
  count,
  notes,
  accent,
  onEditNote,
}: {
  count: number | null
  notes: NoteDTO[]
  accent: string
  onEditNote?: (note: NoteDTO) => void
}) {
  const style = { background: tint(accent), border: `2px solid ${accent}` }
  const hasNotes = notes.length > 0
  const clickable = hasNotes && onEditNote != null
  return (
    <div
      className={`chip${hasNotes ? ' chip--has-popover' : ''}${clickable ? ' chip--clickable' : ''}`}
      style={style}
      tabIndex={hasNotes ? 0 : undefined}
      onClick={clickable ? () => onEditNote!(notes[0]) : undefined}
    >
      <span className="chip-label">Notes</span>
      <span className="chip-value">{count == null ? '—' : count}</span>
      {hasNotes && (
        <div className="chip-popover" role="tooltip">
          {notes.map((n) => (
            <button
              key={String(n.id)}
              type="button"
              className="chip-popover-note"
              onClick={
                onEditNote
                  ? (e) => {
                      e.stopPropagation()
                      onEditNote(n)
                    }
                  : undefined
              }
            >
              {n.note_type && <span className="chip-popover-type">{titleCase(n.note_type)}</span>}
              <span>{n.text}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
