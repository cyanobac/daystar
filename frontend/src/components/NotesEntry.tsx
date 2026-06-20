import { useState } from 'react'
import type { NoteDTO } from '../api/client'
import { useCreateNote, useDeleteNote, useRecentNotes, useUpdateNote } from '../api/queries'
import { toStartTs } from '../viewmodel/foods'
import {
  copyIntoNoteForm,
  DEFAULT_NOTE_TYPE,
  editNoteFormFromNote,
  initialNoteFormState,
  NOTE_MAX_LENGTH,
  noteFormsEqual,
  resetNoteFormKeepingDateTime,
  type NoteFormState,
  type NoteType,
} from '../viewmodel/notes'
import { NoteTypeSelect } from './NoteTypeSelect'
import { RecentNotesList } from './RecentNotesList'

const PAGE_SIZE = 50

interface NotesEntryProps {
  onClose: () => void
  /** When opened from a day-view click, pre-load this note for editing. */
  initialEdit?: NoteDTO | null
}

/** Coerce a DTO's nullable note_type string back to a known period type. */
function asNoteType(value: string | null): NoteType {
  return value === 'day' || value === 'week' || value === 'month' || value === 'year'
    ? value
    : DEFAULT_NOTE_TYPE
}

/**
 * The Notes quick-entry screen: a free-text log form (no catalog) plus a paged
 * recent list. Submit keeps the date/time for fast multi-entry; Copy fills the
 * form from a row but resets date/time to now; Edit loads a row for an in-place
 * Update. Mutations invalidate the day bundles so the day view refreshes on
 * return (notes aren't rendered there yet, but the wiring is ready).
 */
export function NotesEntry({ onClose, initialEdit }: NotesEntryProps) {
  const [page, setPage] = useState(0)
  const { data: recent = [], isLoading: recentLoading } = useRecentNotes(page)
  const createNote = useCreateNote()
  const updateNote = useUpdateNote()
  const deleteNote = useDeleteNote()

  // When opened on a clicked note, seed edit mode from it; else add-mode.
  const seedNote = initialEdit && typeof initialEdit.id === 'number' ? initialEdit : null
  const seedForm = seedNote
    ? editNoteFormFromNote({
        timestamp: seedNote.timestamp,
        noteType: asNoteType(seedNote.note_type),
        content: seedNote.text ?? '',
      })
    : null

  const [form, setForm] = useState<NoteFormState>(() => seedForm ?? initialNoteFormState())
  // Whether the user changed the date/time away from the auto-prefilled now —
  // drives whether Copy refreshes the timestamp or preserves the chosen one. A
  // seeded edit keeps the row's own time.
  const [dateTimeDirty, setDateTimeDirty] = useState(seedForm != null)
  // Edit mode: the id of the row being edited (null = add mode) plus the values
  // it was loaded with, so Update stays disabled until something changes.
  const [editingId, setEditingId] = useState<number | null>(
    seedNote ? (seedNote.id as number) : null,
  )
  const [editBaseline, setEditBaseline] = useState<NoteFormState | null>(seedForm)

  function exitEditMode() {
    setEditingId(null)
    setEditBaseline(null)
  }

  function patch(p: Partial<NoteFormState>) {
    setForm((f) => ({ ...f, ...p }))
  }

  function patchDateTime(p: Partial<Pick<NoteFormState, 'date' | 'time'>>) {
    setDateTimeDirty(true)
    setForm((f) => ({ ...f, ...p }))
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    const body = {
      ts: toStartTs(form.date, form.time),
      note_type: form.noteType,
      content: form.content,
    }
    if (editingId == null) {
      // Add: keep the date/time for fast multi-entry at one timestamp.
      createNote.mutate(body, { onSuccess: () => setForm((f) => resetNoteFormKeepingDateTime(f)) })
    } else {
      // Update: write the change, then return to a fresh add-mode form.
      updateNote.mutate(
        { id: editingId, body },
        {
          onSuccess: () => {
            setForm(initialNoteFormState())
            setDateTimeDirty(false)
            exitEditMode()
          },
        },
      )
    }
  }

  function onCopy(note: NoteDTO) {
    setForm((f) =>
      copyIntoNoteForm(
        f,
        { noteType: asNoteType(note.note_type), content: note.text ?? '' },
        { keepDateTime: dateTimeDirty },
      ),
    )
    exitEditMode()
  }

  function onEdit(note: NoteDTO) {
    if (typeof note.id !== 'number') return
    const next = editNoteFormFromNote({
      timestamp: note.timestamp,
      noteType: asNoteType(note.note_type),
      content: note.text ?? '',
    })
    setForm(next)
    setEditBaseline(next)
    setEditingId(note.id)
    // The loaded timestamp is the row's own (not now), so treat it as a
    // user-chosen time for any subsequent Copy.
    setDateTimeDirty(true)
  }

  function onDelete(note: NoteDTO) {
    if (typeof note.id !== 'number') return
    if (!window.confirm('Delete this note?')) return
    deleteNote.mutate(note.id)
  }

  // The page returned fewer than a full page → there's nothing after it.
  const hasMore = recent.length === PAGE_SIZE

  const editing = editingId != null
  const emptyContent = form.content.trim() === ''
  // Update is disabled until the form differs from the row it was loaded with.
  const noEditChanges = editing && editBaseline != null && noteFormsEqual(form, editBaseline)
  const submitDisabled = emptyContent || (editing ? noEditChanges || updateNote.isPending : createNote.isPending)

  return (
    <div className="entry-screen">
      <header className="entry-header">
        <button className="nav-btn" onClick={onClose} aria-label="Back to day view">
          ←
        </button>
        <h1>Notes Entry</h1>
      </header>

      <form className="entry-form" onSubmit={onSubmit}>
        <div className="field">
          <label htmlFor="note-date">Date</label>
          <input
            id="note-date"
            type="date"
            value={form.date}
            onChange={(e) => patchDateTime({ date: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="note-time">Time</label>
          <input
            id="note-time"
            type="time"
            value={form.time}
            onChange={(e) => patchDateTime({ time: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="note-type">Type</label>
          <NoteTypeSelect value={form.noteType} onChange={(noteType) => patch({ noteType })} />
        </div>
        <div className="field field-full">
          <label htmlFor="note-content">
            Note
            <span className="entry-counter">
              {form.content.length}/{NOTE_MAX_LENGTH}
            </span>
          </label>
          <textarea
            id="note-content"
            className="entry-textarea"
            rows={3}
            maxLength={NOTE_MAX_LENGTH}
            value={form.content}
            onChange={(e) => patch({ content: e.target.value })}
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

      {(createNote.isError || updateNote.isError) && <p className="error">Failed to save note.</p>}

      <RecentNotesList
        notes={recent}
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
