import { describe, expect, it } from 'vitest'
import type { FoodTypeDTO } from '../api/client'
import {
  COFFEE_FOOD_ID,
  copyIntoForm,
  editFormFromFood,
  filterFoodTypes,
  formsEqual,
  initialFormState,
  nowDateTime,
  resetFormKeepingDateTime,
  toStartTs,
  truncateDetails,
  type FoodFormState,
} from './foods'

function ft(id: number, name: string, type: string, qualifiers: string | null = null): FoodTypeDTO {
  return { id, name, type, qualifiers, score: 0 }
}

const CATALOG: FoodTypeDTO[] = [
  ft(3, 'Egg', 'breakfast'),
  ft(1, 'Coffee', 'beverage', 'black'),
  ft(2, 'Bread', 'breakfast', 'sourdough'),
  ft(4, 'Apple', 'veggie'),
]

describe('nowDateTime', () => {
  it('splits a Date into zero-padded local date + HH:MM', () => {
    expect(nowDateTime(new Date(2026, 5, 9, 8, 3))).toEqual({ date: '2026-06-09', time: '08:03' })
  })
})

describe('toStartTs', () => {
  it('joins date + HH:MM into a naive-local ISO with seconds', () => {
    expect(toStartTs('2026-06-19', '08:30')).toBe('2026-06-19T08:30:00')
  })

  it('passes through a time that already has seconds', () => {
    expect(toStartTs('2026-06-19', '08:30:15')).toBe('2026-06-19T08:30:15')
  })
})

describe('filterFoodTypes', () => {
  it('sorts by type then name with an empty query', () => {
    const out = filterFoodTypes(CATALOG, '')
    expect(out.map((f) => f.name)).toEqual(['Coffee', 'Bread', 'Egg', 'Apple'])
  })

  it('substring-filters across name, type, and qualifiers (case-insensitive)', () => {
    expect(filterFoodTypes(CATALOG, 'sour').map((f) => f.name)).toEqual(['Bread'])
    expect(filterFoodTypes(CATALOG, 'BREAKFAST').map((f) => f.name)).toEqual(['Bread', 'Egg'])
    expect(filterFoodTypes(CATALOG, 'coff').map((f) => f.name)).toEqual(['Coffee'])
  })

  it('does not mutate the input list', () => {
    const copy = [...CATALOG]
    filterFoodTypes(CATALOG, '')
    expect(CATALOG).toEqual(copy)
  })
})

describe('truncateDetails', () => {
  it('returns "" for null/undefined/empty', () => {
    expect(truncateDetails(null)).toBe('')
    expect(truncateDetails(undefined)).toBe('')
    expect(truncateDetails('')).toBe('')
  })

  it('passes through short strings and ellipsizes past the max', () => {
    expect(truncateDetails('hi')).toBe('hi')
    expect(truncateDetails('x'.repeat(45))).toBe(`${'x'.repeat(40)}…`)
    expect(truncateDetails('toolong', 4)).toBe('tool…')
  })
})

describe('resetFormKeepingDateTime', () => {
  it('resets food/qty/details to defaults but keeps date/time', () => {
    const prev: FoodFormState = {
      date: '2026-06-19',
      time: '08:30',
      foodId: 9,
      qty: 5,
      details: 'oatmeal',
    }
    expect(resetFormKeepingDateTime(prev)).toEqual({
      date: '2026-06-19',
      time: '08:30',
      foodId: COFFEE_FOOD_ID,
      qty: 2,
      details: '',
    })
  })
})

describe('copyIntoForm', () => {
  const prev: FoodFormState = {
    date: '2026-06-19',
    time: '08:00',
    foodId: COFFEE_FOOD_ID,
    qty: 2,
    details: 'black',
  }
  const copied = { foodId: 9, qty: 1, details: 'power smoothie' }

  it('refreshes date/time to now when not dirty (pristine timestamp)', () => {
    const out = copyIntoForm(prev, copied, {
      keepDateTime: false,
      now: new Date(2026, 5, 19, 11, 5),
    })
    expect(out).toEqual({
      date: '2026-06-19',
      time: '11:05',
      foodId: 9,
      qty: 1,
      details: 'power smoothie',
    })
  })

  it('preserves the user-chosen date/time when dirty', () => {
    const out = copyIntoForm(prev, copied, {
      keepDateTime: true,
      now: new Date(2026, 5, 19, 11, 5),
    })
    expect(out).toEqual({
      date: '2026-06-19',
      time: '08:00',
      foodId: 9,
      qty: 1,
      details: 'power smoothie',
    })
  })
})

describe('editFormFromFood', () => {
  it('keeps the row’s own date/time (split from its start)', () => {
    expect(
      editFormFromFood({
        start: '2026-06-19T08:30:00',
        foodId: 9,
        qty: 3,
        details: 'oatmeal',
      }),
    ).toEqual({ date: '2026-06-19', time: '08:30', foodId: 9, qty: 3, details: 'oatmeal' })
  })

  it('falls back to now when the row has no start', () => {
    expect(
      editFormFromFood({ start: null, foodId: 1, qty: 2, details: '' }, new Date(2026, 5, 19, 7, 4)),
    ).toEqual({ date: '2026-06-19', time: '07:04', foodId: 1, qty: 2, details: '' })
  })
})

describe('formsEqual', () => {
  const base: FoodFormState = {
    date: '2026-06-19',
    time: '08:30',
    foodId: 1,
    qty: 2,
    details: 'x',
  }

  it('is true for identical field values', () => {
    expect(formsEqual(base, { ...base })).toBe(true)
  })

  it('is false when any field differs', () => {
    expect(formsEqual(base, { ...base, qty: 3 })).toBe(false)
    expect(formsEqual(base, { ...base, time: '08:31' })).toBe(false)
    expect(formsEqual(base, { ...base, details: '' })).toBe(false)
  })
})

describe('initialFormState', () => {
  it('prefills now with Coffee + qty 2', () => {
    expect(initialFormState(new Date(2026, 5, 9, 8, 3))).toEqual({
      date: '2026-06-09',
      time: '08:03',
      foodId: COFFEE_FOOD_ID,
      qty: 2,
      details: '',
    })
  })
})
