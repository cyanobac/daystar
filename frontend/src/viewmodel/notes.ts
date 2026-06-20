// Pure helpers for the notes quick-entry screen (the tested core; the React
// components wire these into state). Mirrors viewmodel/foods.ts — notes are
// point events like foods, but log free text against a fixed period type instead
// of a catalog item. Reuses the generic date/string helpers from foods.ts.

import type { NoteCreateRequest } from '../api/client'
import { nowDateTime, splitNaiveTs } from './foods'

/** The note period type, as the API label (mapped to a TINYINT server-side). */
export type NoteType = NoteCreateRequest['note_type']

/** The fixed period catalog for the picker — display label per API value. */
export const NOTE_TYPES: { value: NoteType; label: string }[] = [
  { value: 'day', label: 'Day' },
  { value: 'week', label: 'Week' },
  { value: 'month', label: 'Month' },
  { value: 'year', label: 'Year' },
]

/** The most granular/common period; the form default. */
export const DEFAULT_NOTE_TYPE: NoteType = 'day'

/** The note body column is VARCHAR(240); the form enforces the same cap. */
export const NOTE_MAX_LENGTH = 240

export interface NoteFormState {
  date: string // YYYY-MM-DD (native date input)
  time: string // HH:MM (native time input)
  noteType: NoteType
  content: string
}

/** A fresh, empty form prefilled to `now` (Day, blank content). */
export function initialNoteFormState(now: Date = new Date()): NoteFormState {
  const { date, time } = nowDateTime(now)
  return { date, time, noteType: DEFAULT_NOTE_TYPE, content: '' }
}

/**
 * After a submit: reset the type to the default and content to "" but KEEP the
 * date/time (fast multi-entry at one timestamp).
 */
export function resetNoteFormKeepingDateTime(prev: NoteFormState): NoteFormState {
  return { ...prev, noteType: DEFAULT_NOTE_TYPE, content: '' }
}

/**
 * Fill the form from a copied note. By default the timestamp is refreshed to
 * now; but when the user has already changed the date/time away from the
 * auto-prefilled now (`keepDateTime: true`), preserve their chosen time.
 */
export function copyIntoNoteForm(
  prev: NoteFormState,
  copied: { noteType: NoteType; content: string },
  opts: { keepDateTime: boolean; now?: Date },
): NoteFormState {
  const { date, time } = opts.keepDateTime
    ? { date: prev.date, time: prev.time }
    : nowDateTime(opts.now)
  return { date, time, noteType: copied.noteType, content: copied.content }
}

/**
 * Build a form state from an existing note for **editing** — unlike Copy, this
 * keeps the row's own date/time (you're editing that entry, not logging a new
 * one). Falls back to now if the row somehow has no timestamp.
 */
export function editNoteFormFromNote(
  note: { timestamp: string | null; noteType: NoteType; content: string },
  now: Date = new Date(),
): NoteFormState {
  const { date, time } = note.timestamp ? splitNaiveTs(note.timestamp) : nowDateTime(now)
  return { date, time, noteType: note.noteType, content: note.content }
}

/** Field-wise equality — used to keep the Update button disabled until a change. */
export function noteFormsEqual(a: NoteFormState, b: NoteFormState): boolean {
  return (
    a.date === b.date &&
    a.time === b.time &&
    a.noteType === b.noteType &&
    a.content === b.content
  )
}
