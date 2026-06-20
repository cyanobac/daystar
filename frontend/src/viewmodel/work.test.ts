import { describe, expect, it } from 'vitest'
import type { WorkTypeDTO } from '../api/client'
import {
  copyIntoWorkForm,
  DEFAULT_WORK_TYPE_ID,
  editWorkFormFromSession,
  filterWorkTypes,
  initialWorkFormState,
  resetWorkFormKeepingDateRange,
  toStartEndTs,
  workEntryEditInit,
  workEntryInit,
  workFormsEqual,
  type WorkFormState,
} from './work'

function wt(id: number, name: string, description: string | null = null): WorkTypeDTO {
  return { id, name, description }
}

const CATALOG: WorkTypeDTO[] = [
  wt(1, 'daystar', 'Health tracking'),
  wt(3, 'driving', 'Driving people places'),
  wt(2, 'shopping', 'Grocery shopping'),
]

describe('toStartEndTs', () => {
  it('builds same-day start/end when end >= start', () => {
    expect(toStartEndTs('2026-06-19', '14:30', '15:15')).toEqual({
      start_ts: '2026-06-19T14:30:00',
      end_ts: '2026-06-19T15:15:00',
    })
  })

  it('rolls end to the next day when end < start (crosses midnight)', () => {
    expect(toStartEndTs('2026-06-19', '23:30', '00:30')).toEqual({
      start_ts: '2026-06-19T23:30:00',
      end_ts: '2026-06-20T00:30:00',
    })
  })

  it('rolls the month/year boundary correctly', () => {
    expect(toStartEndTs('2026-12-31', '23:00', '01:00').end_ts).toBe('2027-01-01T01:00:00')
  })

  it('treats a blank end as an open session (null end_ts)', () => {
    expect(toStartEndTs('2026-06-19', '14:30', '')).toEqual({
      start_ts: '2026-06-19T14:30:00',
      end_ts: null,
    })
  })

  it('equal start/end is a same-day zero-length span', () => {
    expect(toStartEndTs('2026-06-19', '14:30', '14:30').end_ts).toBe('2026-06-19T14:30:00')
  })
})

describe('filterWorkTypes', () => {
  it('sorts by name with an empty query', () => {
    expect(filterWorkTypes(CATALOG, '').map((w) => w.name)).toEqual([
      'daystar',
      'driving',
      'shopping',
    ])
  })

  it('substring-filters across name + description (case-insensitive)', () => {
    expect(filterWorkTypes(CATALOG, 'grocery').map((w) => w.name)).toEqual(['shopping'])
    expect(filterWorkTypes(CATALOG, 'DAY').map((w) => w.name)).toEqual(['daystar'])
  })

  it('does not mutate the input list', () => {
    const copy = [...CATALOG]
    filterWorkTypes(CATALOG, '')
    expect(CATALOG).toEqual(copy)
  })
})

describe('initialWorkFormState', () => {
  it('prefills Start = now and End blank (clock-in default), with the default type', () => {
    expect(initialWorkFormState(new Date(2026, 5, 19, 8, 3))).toEqual({
      date: '2026-06-19',
      startTime: '08:03',
      endTime: '',
      typeId: DEFAULT_WORK_TYPE_ID,
      details: '',
    })
  })

  it('a fresh entry logs an open session (blank End → null end_ts)', () => {
    const f = initialWorkFormState(new Date(2026, 5, 19, 8, 3))
    expect(toStartEndTs(f.date, f.startTime, f.endTime).end_ts).toBeNull()
  })
})

describe('resetWorkFormKeepingDateRange', () => {
  it('resets type/details but keeps the date + times', () => {
    const prev: WorkFormState = {
      date: '2026-06-19',
      startTime: '14:30',
      endTime: '15:15',
      typeId: 4,
      details: 'planning',
    }
    expect(resetWorkFormKeepingDateRange(prev)).toEqual({
      date: '2026-06-19',
      startTime: '14:30',
      endTime: '15:15',
      typeId: DEFAULT_WORK_TYPE_ID,
      details: '',
    })
  })
})

describe('copyIntoWorkForm', () => {
  const prev: WorkFormState = {
    date: '2026-06-19',
    startTime: '14:30',
    endTime: '15:15',
    typeId: 1,
    details: 'x',
  }
  const copied = { typeId: 2, details: 'errands' }

  it('refreshes to a fresh now-range when not dirty (Start now, End blank)', () => {
    const out = copyIntoWorkForm(prev, copied, {
      keepDateRange: false,
      now: new Date(2026, 5, 19, 11, 5),
    })
    expect(out).toEqual({
      date: '2026-06-19',
      startTime: '11:05',
      endTime: '',
      typeId: 2,
      details: 'errands',
    })
  })

  it('preserves the user-chosen span when dirty', () => {
    const out = copyIntoWorkForm(prev, copied, {
      keepDateRange: true,
      now: new Date(2026, 5, 19, 11, 5),
    })
    expect(out).toEqual({
      date: '2026-06-19',
      startTime: '14:30',
      endTime: '15:15',
      typeId: 2,
      details: 'errands',
    })
  })
})

describe('editWorkFormFromSession', () => {
  it('keeps the row’s own date + start/end times', () => {
    expect(
      editWorkFormFromSession({
        start: '2026-06-19T14:30:00',
        end: '2026-06-19T15:15:00',
        typeId: 2,
        details: 'shopping run',
      }),
    ).toEqual({
      date: '2026-06-19',
      startTime: '14:30',
      endTime: '15:15',
      typeId: 2,
      details: 'shopping run',
    })
  })

  it('loads a blank end for an open session, and round-trips via toStartEndTs', () => {
    const form = editWorkFormFromSession({
      start: '2026-06-19T14:30:00',
      end: null,
      typeId: 1,
      details: '',
    })
    expect(form.endTime).toBe('')
    expect(toStartEndTs(form.date, form.startTime, form.endTime).end_ts).toBeNull()
  })

  it('round-trips a cross-midnight session (next-day end shows as end < start)', () => {
    const form = editWorkFormFromSession({
      start: '2026-06-19T23:30:00',
      end: '2026-06-20T00:30:00',
      typeId: 1,
      details: '',
    })
    expect(form).toMatchObject({ date: '2026-06-19', startTime: '23:30', endTime: '00:30' })
    expect(toStartEndTs(form.date, form.startTime, form.endTime).end_ts).toBe(
      '2026-06-20T00:30:00',
    )
  })
})

describe('workEntryInit', () => {
  const now = new Date(2026, 5, 19, 14, 5)

  it('returns a fresh add-mode form when there is no open session', () => {
    expect(workEntryInit(null, now)).toEqual({
      form: initialWorkFormState(now),
      editingId: null,
      editBaseline: null,
      dateRangeDirty: false,
    })
  })

  it('prefills an open session as an edit with End=now (Update enabled)', () => {
    const init = workEntryInit(
      { id: 9, start: '2026-06-19T09:00:00', end: null, typeId: 2, details: 'in progress' },
      now,
    )
    expect(init.editingId).toBe(9)
    expect(init.dateRangeDirty).toBe(true)
    // Form prefilled with the session's start + End set to now.
    expect(init.form).toEqual({
      date: '2026-06-19',
      startTime: '09:00',
      endTime: '14:05',
      typeId: 2,
      details: 'in progress',
    })
    // Baseline keeps the stored blank End, so the form differs immediately
    // (Update is enabled, not disabled).
    expect(init.editBaseline).toEqual({
      date: '2026-06-19',
      startTime: '09:00',
      endTime: '',
      typeId: 2,
      details: 'in progress',
    })
    expect(workFormsEqual(init.form, init.editBaseline!)).toBe(false)
    // The prefilled End=now completes the session via toStartEndTs.
    expect(toStartEndTs(init.form.date, init.form.startTime, init.form.endTime).end_ts).toBe(
      '2026-06-19T14:05:00',
    )
  })
})

describe('workEntryEditInit', () => {
  const now = new Date(2026, 5, 19, 14, 5)

  it('loads a closed session as an edit with its real end (baseline == form)', () => {
    const init = workEntryEditInit(
      { id: 7, start: '2026-06-19T09:00:00', end: '2026-06-19T11:30:00', typeId: 3, details: 'done' },
      now,
    )
    expect(init.editingId).toBe(7)
    expect(init.dateRangeDirty).toBe(true)
    expect(init.form).toEqual({
      date: '2026-06-19',
      startTime: '09:00',
      endTime: '11:30', // the row's real end, not now
      typeId: 3,
      details: 'done',
    })
    // Loaded as-is, so Update stays disabled until the user changes something.
    expect(init.editBaseline).toEqual(init.form)
    expect(workFormsEqual(init.form, init.editBaseline!)).toBe(true)
  })
})

describe('workFormsEqual', () => {
  const base: WorkFormState = {
    date: '2026-06-19',
    startTime: '14:30',
    endTime: '15:15',
    typeId: 1,
    details: 'x',
  }

  it('is true for identical field values', () => {
    expect(workFormsEqual(base, { ...base })).toBe(true)
  })

  it('is false when any field differs', () => {
    expect(workFormsEqual(base, { ...base, endTime: '15:16' })).toBe(false)
    expect(workFormsEqual(base, { ...base, typeId: 2 })).toBe(false)
    expect(workFormsEqual(base, { ...base, details: '' })).toBe(false)
  })
})
