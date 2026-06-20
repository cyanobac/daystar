import type { WorkSessionDTO } from '../api/client'
import { truncateDetails } from '../viewmodel/foods'

interface RecentWorkSessionsListProps {
  sessions: WorkSessionDTO[]
  page: number
  hasMore: boolean
  isLoading: boolean
  /** The id of the row currently being edited (highlighted), or null. */
  editingId: number | null
  onPage: (delta: number) => void
  onEdit: (session: WorkSessionDTO) => void
  onCopy: (session: WorkSessionDTO) => void
  onDelete: (session: WorkSessionDTO) => void
}

/** HH:MM from a naive-local ISO timestamp (or "" when null). */
function hhmm(ts: string | null): string {
  if (!ts) return ''
  const [, rest = ''] = ts.split('T')
  return rest.slice(0, 5)
}

/** "YYYY-MM-DD" date part of the start, or "—". */
function startDate(start: string | null): string {
  return start ? (start.split('T')[0] ?? '—') : '—'
}

/** "14:30–15:15", "14:30–…" for an open session, or "" if no start. */
function timeRange(session: WorkSessionDTO): string {
  const start = hhmm(session.start)
  if (!start) return ''
  return `${start}–${session.end ? hhmm(session.end) : '…'}`
}

function workName(workType: WorkSessionDTO['work_type']): string {
  return typeof workType?.name === 'string' ? workType.name : '—'
}

/**
 * The recent work-sessions list: newest first, paged 50 at a time (◀/▶). Each
 * row shows date / start–end / type / truncated details with Edit / Delete /
 * Copy (mirror of RecentFoodsList).
 */
export function RecentWorkSessionsList({
  sessions,
  page,
  hasMore,
  isLoading,
  editingId,
  onPage,
  onEdit,
  onCopy,
  onDelete,
}: RecentWorkSessionsListProps) {
  return (
    <section className="recent-entries">
      <div className="recent-header">
        <h2>Recent</h2>
        <div className="recent-paging">
          <button
            className="nav-btn"
            onClick={() => onPage(-1)}
            disabled={page === 0}
            aria-label="Newer work sessions"
          >
            ◀
          </button>
          <span className="recent-page-num">{page + 1}</span>
          <button
            className="nav-btn"
            onClick={() => onPage(1)}
            disabled={!hasMore}
            aria-label="Older work sessions"
          >
            ▶
          </button>
        </div>
      </div>
      {isLoading ? (
        <p className="recent-empty">Loading…</p>
      ) : sessions.length === 0 ? (
        <p className="recent-empty">No work sessions logged.</p>
      ) : (
        <ul className="recent-list">
          {sessions.map((session) => {
            const isEditing = typeof session.id === 'number' && session.id === editingId
            return (
              <li key={session.id} className={isEditing ? 'recent-row editing' : 'recent-row'}>
                <span className="recent-date">{startDate(session.start)}</span>
                <span className="recent-range">{timeRange(session)}</span>
                <span className="recent-name">{workName(session.work_type)}</span>
                <span className="recent-details">{truncateDetails(session.details)}</span>
                <span className="recent-actions">
                  <button className="link-btn" onClick={() => onEdit(session)}>
                    Edit
                  </button>
                  <button className="link-btn danger" onClick={() => onDelete(session)}>
                    Delete
                  </button>
                  <button className="link-btn" onClick={() => onCopy(session)}>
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
