import { describe, expect, it } from 'vitest'
import {
  copyIntoNoteForm,
  DEFAULT_NOTE_TYPE,
  editNoteFormFromNote,
  initialNoteFormState,
  NOTE_TYPES,
  noteFormsEqual,
  resetNoteFormKeepingDateTime,
  type NoteFormState,
} from './notes'

// A fixed "now" so the date/time-prefilled helpers are deterministic.
const NOW = new Date(2026, 5, 19, 9, 5) // 2026-06-19 09:05 local

const FILLED: NoteFormState = {
  date: '2026-06-10',
  time: '22:15',
  noteType: 'week',
  content: 'weekly review',
}

describe('NOTE_TYPES', () => {
  it('covers the four period labels in order', () => {
    expect(NOTE_TYPES.map((t) => t.value)).toEqual(['day', 'week', 'month', 'year'])
    expect(NOTE_TYPES.map((t) => t.label)).toEqual(['Day', 'Week', 'Month', 'Year'])
  })

  it('defaults to day', () => {
    expect(DEFAULT_NOTE_TYPE).toBe('day')
  })
})

describe('initialNoteFormState', () => {
  it('prefills now with the default type and blank content', () => {
    expect(initialNoteFormState(NOW)).toEqual({
      date: '2026-06-19',
      time: '09:05',
      noteType: 'day',
      content: '',
    })
  })
})

describe('resetNoteFormKeepingDateTime', () => {
  it('resets type + content but keeps the date/time', () => {
    expect(resetNoteFormKeepingDateTime(FILLED)).toEqual({
      date: '2026-06-10',
      time: '22:15',
      noteType: 'day',
      content: '',
    })
  })
})

describe('copyIntoNoteForm', () => {
  it('refreshes the timestamp to now when not dirty', () => {
    expect(
      copyIntoNoteForm(FILLED, { noteType: 'month', content: 'copied' }, {
        keepDateTime: false,
        now: NOW,
      }),
    ).toEqual({ date: '2026-06-19', time: '09:05', noteType: 'month', content: 'copied' })
  })

  it('preserves a user-chosen time when dirty', () => {
    expect(
      copyIntoNoteForm(FILLED, { noteType: 'month', content: 'copied' }, {
        keepDateTime: true,
        now: NOW,
      }),
    ).toEqual({ date: '2026-06-10', time: '22:15', noteType: 'month', content: 'copied' })
  })
})

describe('editNoteFormFromNote', () => {
  it("keeps the row's own date/time", () => {
    expect(
      editNoteFormFromNote(
        { timestamp: '2026-02-27T11:00:00', noteType: 'year', content: 'felt good' },
        NOW,
      ),
    ).toEqual({ date: '2026-02-27', time: '11:00', noteType: 'year', content: 'felt good' })
  })

  it('falls back to now when the row has no timestamp', () => {
    expect(editNoteFormFromNote({ timestamp: null, noteType: 'day', content: 'x' }, NOW)).toEqual({
      date: '2026-06-19',
      time: '09:05',
      noteType: 'day',
      content: 'x',
    })
  })
})

describe('noteFormsEqual', () => {
  it('is true for identical forms and false when any field differs', () => {
    expect(noteFormsEqual(FILLED, { ...FILLED })).toBe(true)
    expect(noteFormsEqual(FILLED, { ...FILLED, content: 'changed' })).toBe(false)
    expect(noteFormsEqual(FILLED, { ...FILLED, noteType: 'day' })).toBe(false)
    expect(noteFormsEqual(FILLED, { ...FILLED, time: '22:16' })).toBe(false)
  })
})
