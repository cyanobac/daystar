import { useMemo, useState } from 'react'
import type { WorkSessionDTO } from '../api/client'
import {
  useCreateWorkSession,
  useDeleteWorkSession,
  useOpenWorkSession,
  useRecentWorkSessions,
  useUpdateWorkSession,
  useWorkTypes,
} from '../api/queries'
import {
  copyIntoWorkForm,
  DEFAULT_WORK_TYPE_ID,
  editWorkFormFromSession,
  initialWorkFormState,
  resetWorkFormKeepingDateRange,
  toStartEndTs,
  workEntryEditInit,
  workEntryInit,
  workFormsEqual,
  type WorkEntryInit,
  type WorkFormState,
} from '../viewmodel/work'
import { WorkTypeCombobox } from './WorkTypeCombobox'
import { RecentWorkSessionsList } from './RecentWorkSessionsList'

const PAGE_SIZE = 50

interface WorkEntryProps {
  onClose: () => void
  /** When opened from a day-view click, pre-load this work session for editing. */
  initialEdit?: WorkSessionDTO | null
}

/** Map a WorkSessionDTO to the {id,start,end,typeId,details} edit shape. */
function editShape(s: WorkSessionDTO & { id: number }) {
  return {
    id: s.id,
    start: s.start,
    end: s.end,
    typeId: typeof s.work_type?.id === 'number' ? s.work_type.id : DEFAULT_WORK_TYPE_ID,
    details: s.details ?? '',
  }
}

/**
 * Outer Work Entry screen: resolves the currently-open session first so the form
 * can mount with its initial state already decided (an open session prefills as
 * an edit-to-complete; otherwise a fresh add-mode form). A clicked `initialEdit`
 * session wins, loading that row as a normal edit. Gating here keeps the inner
 * form's `useState` initializers pure — no set-state-in-effect.
 */
export function WorkEntry({ onClose, initialEdit }: WorkEntryProps) {
  const openQuery = useOpenWorkSession()

  // A clicked session loads as a plain edit without needing the open-session query.
  if (initialEdit && typeof initialEdit.id === 'number') {
    const init = workEntryEditInit(editShape(initialEdit as WorkSessionDTO & { id: number }))
    return <WorkEntryForm initial={init} onClose={onClose} />
  }

  if (openQuery.isPending) {
    return (
      <div className="entry-screen">
        <EntryHeader onClose={onClose} />
        <p className="recent-empty">Loading…</p>
      </div>
    )
  }

  const open = openQuery.data
  const init = workEntryInit(
    open && typeof open.id === 'number'
      ? editShape(open as WorkSessionDTO & { id: number })
      : null,
  )
  return <WorkEntryForm initial={init} onClose={onClose} />
}

function EntryHeader({ onClose }: { onClose: () => void }) {
  return (
    <header className="entry-header">
      <button className="nav-btn" onClick={onClose} aria-label="Back to day view">
        ←
      </button>
      <h1>Work Entry</h1>
    </header>
  )
}

interface WorkEntryFormProps {
  initial: WorkEntryInit
  onClose: () => void
}

/**
 * The Work quick-entry form (mirror of FoodsEntry): a log-against-the-catalog
 * form (Date + Start + End + type + details) plus a paged recent list. Submit
 * keeps the date/times for fast multi-entry; Copy fills type/details and resets
 * the times to now (unless changed); Edit loads a row, Submit→Update. When the
 * screen opens with an in-progress (open) session, `initial` prefills it as an
 * edit with End=now so a single Update completes it.
 */
function WorkEntryForm({ initial, onClose }: WorkEntryFormProps) {
  const { data: workTypes = [] } = useWorkTypes()
  const [page, setPage] = useState(0)
  const { data: recent = [], isLoading: recentLoading } = useRecentWorkSessions(page)
  const createWork = useCreateWorkSession()
  const updateWork = useUpdateWorkSession()
  const deleteWork = useDeleteWorkSession()

  const [form, setForm] = useState<WorkFormState>(() => initial.form)
  // Whether the user has manually changed the date/times away from the
  // auto-prefilled now. Drives whether Copy refreshes the span to now.
  const [dateRangeDirty, setDateRangeDirty] = useState(initial.dateRangeDirty)
  // Edit mode: the id of the row being edited (null = add mode) plus the form
  // values it was loaded with, so Update stays disabled until something changes.
  const [editingId, setEditingId] = useState<number | null>(initial.editingId)
  const [editBaseline, setEditBaseline] = useState<WorkFormState | null>(initial.editBaseline)
  // The open session auto-loaded on entry (for the resume hint); cleared once the
  // user moves off it.
  const [resumedOpenId] = useState(initial.editingId)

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
  // Show the resume hint while still editing the open session we auto-loaded.
  const resumingOpen = editing && editingId === resumedOpenId

  return (
    <div className="entry-screen">
      <EntryHeader onClose={onClose} />

      {resumingOpen && (
        <p className="entry-hint">
          Resuming an open session — End is set to now. Review and Update to complete it.
        </p>
      )}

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
        <div className="field field-full">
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
