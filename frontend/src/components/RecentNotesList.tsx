import type { NoteDTO } from '../api/client'
import { truncateDetails } from '../viewmodel/foods'
import { NOTE_TYPES } from '../viewmodel/notes'

interface RecentNotesListProps {
  notes: NoteDTO[]
  page: number
  hasMore: boolean
  isLoading: boolean
  /** The id of the row currently being edited (highlighted), or null. */
  editingId: number | null
  onPage: (delta: number) => void
  onEdit: (note: NoteDTO) => void
  onCopy: (note: NoteDTO) => void
  onDelete: (note: NoteDTO) => void
}

/** Split a naive-local ISO timestamp ("2026-06-19T08:30:00") into date + HH:MM. */
function splitTimestamp(ts: string | null): { date: string; time: string } {
  if (!ts) return { date: '—', time: '' }
  const [date, rest = ''] = ts.split('T')
  return { date, time: rest.slice(0, 5) }
}

/** The display label for a note's period type ("day" → "Day"). */
function noteTypeLabel(noteType: string | null): string {
  return NOTE_TYPES.find((t) => t.value === noteType)?.label ?? '—'
}

/**
 * The recent-notes list: newest first, paged 50 at a time (◀/▶). Each row shows
 * date / time / period type / truncated content with Edit (load into the form),
 * Delete (confirm first), and Copy (load without its timestamp).
 */
export function RecentNotesList({
  notes,
  page,
  hasMore,
  isLoading,
  editingId,
  onPage,
  onEdit,
  onCopy,
  onDelete,
}: RecentNotesListProps) {
  return (
    <section className="recent-entries">
      <div className="recent-header">
        <h2>Recent</h2>
        <div className="recent-paging">
          <button
            className="nav-btn"
            onClick={() => onPage(-1)}
            disabled={page === 0}
            aria-label="Newer notes"
          >
            ◀
          </button>
          <span className="recent-page-num">{page + 1}</span>
          <button
            className="nav-btn"
            onClick={() => onPage(1)}
            disabled={!hasMore}
            aria-label="Older notes"
          >
            ▶
          </button>
        </div>
      </div>
      {isLoading ? (
        <p className="recent-empty">Loading…</p>
      ) : notes.length === 0 ? (
        <p className="recent-empty">No notes logged.</p>
      ) : (
        <ul className="recent-list">
          {notes.map((note) => {
            const { date, time } = splitTimestamp(note.timestamp)
            const isEditing = typeof note.id === 'number' && note.id === editingId
            return (
              <li key={note.id} className={isEditing ? 'recent-row editing' : 'recent-row'}>
                <span className="recent-date">{date}</span>
                <span className="recent-time">{time}</span>
                <span className="recent-name">{noteTypeLabel(note.note_type)}</span>
                <span className="recent-details">{truncateDetails(note.text)}</span>
                <span className="recent-actions">
                  <button className="link-btn" onClick={() => onEdit(note)}>
                    Edit
                  </button>
                  <button className="link-btn danger" onClick={() => onDelete(note)}>
                    Delete
                  </button>
                  <button className="link-btn" onClick={() => onCopy(note)}>
                    Copy
                  </button>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
