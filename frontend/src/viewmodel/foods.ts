// Pure helpers for the foods quick-entry screen (the tested core; the React
// components wire these into state). No chart/DOM dependencies.

import type { FoodEventDTO, FoodTypeDTO } from '../api/client'

/** The Coffee catalog entry is seeded as id 1 and is the form default. */
export const COFFEE_FOOD_ID = 1

export interface FoodFormState {
  date: string // YYYY-MM-DD (native date input)
  time: string // HH:MM (native time input)
  foodId: number
  qty: number
  details: string
}

/** Pad a number to two digits ("4" -> "04"). */
function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

/**
 * Local "now" split into the {date, time} strings the native inputs expect.
 * Takes an optional Date for deterministic tests; defaults to the real now.
 */
export function nowDateTime(now: Date = new Date()): { date: string; time: string } {
  const date = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`
  const time = `${pad2(now.getHours())}:${pad2(now.getMinutes())}`
  return { date, time }
}

/**
 * Combine the native date + time inputs into the naive-local ISO string the API
 * stores ("2026-06-19T08:30:00"). No timezone suffix — Daystar stores naive
 * local datetimes (see CLAUDE.md / assembler.common).
 */
export function toStartTs(date: string, time: string): string {
  // time inputs may omit seconds; normalize to HH:MM:SS.
  const hhmmss = time.length === 5 ? `${time}:00` : time
  return `${date}T${hhmmss}`
}

/**
 * Sort the catalog (food_type, then food_name) and substring-filter by a query
 * across name + type + qualifiers. Empty query returns the full sorted list.
 */
export function filterFoodTypes(list: FoodTypeDTO[], query: string): FoodTypeDTO[] {
  const sorted = [...list].sort(
    (a, b) => a.type.localeCompare(b.type) || a.name.localeCompare(b.name),
  )
  const q = query.trim().toLowerCase()
  if (!q) return sorted
  return sorted.filter((f) =>
    `${f.name} ${f.type} ${f.qualifiers ?? ''}`.toLowerCase().includes(q),
  )
}

/** First `max` chars of details, with an ellipsis when truncated. */
export function truncateDetails(s: string | null | undefined, max = 40): string {
  if (!s) return ''
  return s.length > max ? `${s.slice(0, max)}…` : s
}

/**
 * After a submit: reset food→Coffee, qty→2, details→"" but KEEP the date/time
 * (fast multi-entry at one timestamp — e.g. coffee + breakfast).
 */
export function resetFormKeepingDateTime(prev: FoodFormState): FoodFormState {
  return { ...prev, foodId: COFFEE_FOOD_ID, qty: 2, details: '' }
}

/**
 * Fill the form from a copied food row. By default the timestamp is refreshed to
 * now; but when the user has already changed the date/time away from the
 * auto-prefilled now (`keepDateTime: true`), preserve their chosen time. This
 * keeps "log past coffee, then Copy its companion smoothie at the same past
 * time" a two-click flow instead of forcing the date/time to be re-entered.
 */
export function copyIntoForm(
  prev: FoodFormState,
  copied: { foodId: number; qty: number; details: string },
  opts: { keepDateTime: boolean; now?: Date },
): FoodFormState {
  const { date, time } = opts.keepDateTime
    ? { date: prev.date, time: prev.time }
    : nowDateTime(opts.now)
  return { date, time, foodId: copied.foodId, qty: copied.qty, details: copied.details }
}

/** A fresh, empty form prefilled to `now` (Coffee, qty 2). */
export function initialFormState(now: Date = new Date()): FoodFormState {
  const { date, time } = nowDateTime(now)
  return { date, time, foodId: COFFEE_FOOD_ID, qty: 2, details: '' }
}

/** Split a naive-local ISO start ("2026-06-19T08:30:00") into {date, HH:MM}. */
export function splitNaiveTs(start: string): { date: string; time: string } {
  const [date, rest = ''] = start.split('T')
  return { date, time: rest.slice(0, 5) }
}

/**
 * Build a form state from an existing food row for **editing** — unlike Copy,
 * this keeps the row's own date/time (you're editing that entry, not logging a
 * new one). Falls back to now if the row somehow has no start.
 */
export function editFormFromFood(
  food: { start: string | null; foodId: number; qty: number; details: string },
  now: Date = new Date(),
): FoodFormState {
  const { date, time } = food.start ? splitNaiveTs(food.start) : nowDateTime(now)
  return { date, time, foodId: food.foodId, qty: food.qty, details: food.details }
}

/**
 * Build an edit-mode form from a bundle/API FoodEventDTO (e.g. clicked from the
 * day view), unpacking the nested `food` object. Falls back to Coffee if the row
 * somehow lacks a food id.
 */
export function editFormFromFoodEvent(food: FoodEventDTO): FoodFormState {
  const foodId = typeof food.food?.id === 'number' ? food.food.id : COFFEE_FOOD_ID
  return editFormFromFood({
    start: food.start,
    foodId,
    qty: typeof food.qty === 'number' ? food.qty : 1,
    details: food.details ?? '',
  })
}

/** Field-wise equality — used to keep the Update button disabled until a change. */
export function formsEqual(a: FoodFormState, b: FoodFormState): boolean {
  return (
    a.date === b.date &&
    a.time === b.time &&
    a.foodId === b.foodId &&
    a.qty === b.qty &&
    a.details === b.details
  )
}
