import { useMemo, useState } from 'react'
import type { WorkSessionDTO } from '../api/client'
import {
  useCreateWorkSession,
  useDeleteWorkSession,
  useRecentWorkSessions,
  useUpdateWorkSession,
  useWorkTypes,
} from '../api/queries'
import {
  copyIntoWorkForm,
  editWorkFormFromSession,
  initialWorkFormState,
  resetWorkFormKeepingDateRange,
  toStartEndTs,
  workFormsEqual,
  type WorkFormState,
} from '../viewmodel/work'
import { WorkTypeCombobox } from './WorkTypeCombobox'
import { RecentWorkSessionsList } from './RecentWorkSessionsList'

const PAGE_SIZE = 50

interface WorkEntryProps {
  onClose: () => void
}

/**
 * The Work quick-entry screen (mirror of FoodsEntry): a log-against-the-catalog
 * form (Date + Start + End + type + details) plus a paged recent list. Submit
 * keeps the date/times for fast multi-entry; Copy fills type/details and resets
 * the times to now (unless changed); Edit loads a row, Submit→Update. Mutations
 * invalidate the day bundles (for when work is rendered on the day view).
 */
export function WorkEntry({ onClose }: WorkEntryProps) {
  const { data: workTypes = [] } = useWorkTypes()
  const [page, setPage] = useState(0)
  const { data: recent = [], isLoading: recentLoading } = useRecentWorkSessions(page)
  const createWork = useCreateWorkSession()
  const updateWork = useUpdateWorkSession()
  const deleteWork = useDeleteWorkSession()

  const [form, setForm] = useState<WorkFormState>(() => initialWorkFormState())
  // Whether the user has manually changed the date/times away from the
  // auto-prefilled now. Drives whether Copy refreshes the span to now.
  const [dateRangeDirty, setDateRangeDirty] = useState(false)
  // Edit mode: the id of the row being edited (null = add mode) plus the form
  // values it was loaded with, so Update stays disabled until something changes.
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editBaseline, setEditBaseline] = useState<WorkFormState | null>(null)

  // The catalog isn't pinned, so fall back to the first entry if the form's
  // default type isn't present (keeps the picker valid without an effect).
  const effectiveTypeId = useMemo(() => {
    if (workTypes.length === 0) return form.typeId
    return workTypes.some((w) => w.id === form.typeId) ? form.typeId : workTypes[0].id
  }, [workTypes, form.typeId])

  function exitEditMode() {
    setEditingId(null)
    setEditBaseline(null)
  }

  function patch(p: Partial<WorkFormState>) {
    setForm((f) => ({ ...f, ...p }))
  }

  function patchDateRange(p: Partial<Pick<WorkFormState, 'date' | 'startTime' | 'endTime'>>) {
    setDateRangeDirty(true)
    setForm((f) => ({ ...f, ...p }))
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    const body = {
      ...toStartEndTs(form.date, form.startTime, form.endTime),
      type_id: effectiveTypeId,
      details: form.details || null,
    }
    if (editingId == null) {
      // Add: keep the date/times for fast multi-entry across the same span.
      createWork.mutate(body, {
        onSuccess: () => setForm((f) => resetWorkFormKeepingDateRange(f)),
      })
    } else {
      // Update: write the change, then return to a fresh add-mode form.
      updateWork.mutate(
        { id: editingId, body },
        {
          onSuccess: () => {
            setForm(initialWorkFormState())
            setDateRangeDirty(false)
            exitEditMode()
          },
        },
      )
    }
  }

  function onCopy(session: WorkSessionDTO) {
    const typeId =
      typeof session.work_type?.id === 'number' ? session.work_type.id : form.typeId
    setForm((f) =>
      copyIntoWorkForm(
        f,
        { typeId, details: session.details ?? '' },
        { keepDateRange: dateRangeDirty },
      ),
    )
    // Copy always produces an add-mode form (even if we were mid-edit).
    exitEditMode()
  }

  function onEdit(session: WorkSessionDTO) {
    if (typeof session.id !== 'number') return
    const typeId =
      typeof session.work_type?.id === 'number' ? session.work_type.id : form.typeId
    const next = editWorkFormFromSession({
      start: session.start,
      end: session.end,
      typeId,
      details: session.details ?? '',
    })
    setForm(next)
    setEditBaseline(next)
    setEditingId(session.id)
    // The loaded span is the row's own (not now), so treat it as user-chosen
    // for any subsequent Copy.
    setDateRangeDirty(true)
  }

  function onDelete(session: WorkSessionDTO) {
    if (typeof session.id !== 'number') return
    if (!window.confirm('Delete this work session?')) return
    deleteWork.mutate(session.id)
  }

  // The page returned fewer than a full page → there's nothing after it.
  const hasMore = recent.length === PAGE_SIZE

  const editing = editingId != null
  // Update is disabled until the form differs from the row it was loaded with.
  const noEditChanges = editing && editBaseline != null && workFormsEqual(form, editBaseline)
  const submitDisabled = editing ? noEditChanges || updateWork.isPending : createWork.isPending

  return (
    <div className="entry-screen">
      <header className="entry-header">
        <button className="nav-btn" onClick={onClose} aria-label="Back to day view">
          ←
        </button>
        <h1>Work Entry</h1>
      </header>

      <form className="entry-form" onSubmit={onSubmit}>
        <div className="field">
          <label htmlFor="work-date">Date</label>
          <input
            id="work-date"
            type="date"
            value={form.date}
            onChange={(e) => patchDateRange({ date: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="work-start">Start</label>
          <input
            id="work-start"
            type="time"
            value={form.startTime}
            onChange={(e) => patchDateRange({ startTime: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="work-end">End</label>
          <input
            id="work-end"
            type="time"
            value={form.endTime}
            onChange={(e) => patchDateRange({ endTime: e.target.value })}
          />
        </div>
        <div className="field field-grow">
          <label>Work</label>
          <WorkTypeCombobox
            workTypes={workTypes}
            value={effectiveTypeId}
            onChange={(typeId) => patch({ typeId })}
          />
        </div>
        <div className="field field-grow">
          <label htmlFor="work-details">Details</label>
          <input
            id="work-details"
            type="text"
            value={form.details}
            onChange={(e) => patch({ details: e.target.value })}
          />
        </div>
        <div className="entry-form-actions">
          <button type="submit" className="primary-btn" disabled={submitDisabled}>
            {editing ? 'Update' : 'Submit'}
          </button>
          <button type="button" className="nav-btn-wide" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>

      {(createWork.isError || updateWork.isError) && (
        <p className="error">Failed to save work session.</p>
      )}

      <RecentWorkSessionsList
        sessions={recent}
        page={page}
        hasMore={hasMore}
        isLoading={recentLoading}
        editingId={editingId}
        onPage={(delta) => setPage((p) => Math.max(0, p + delta))}
        onEdit={onEdit}
        onCopy={onCopy}
        onDelete={onDelete}
      />
    </div>
  )
}
