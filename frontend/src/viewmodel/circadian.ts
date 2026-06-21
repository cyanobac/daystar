// The chart works entirely in circadian minutes: the offset (in minutes) from the
// day's 04:00 anchor. ECharts never sees timestamps. Both the anchor and sample
// timestamps are naive-local ISO strings (no offset), so parsing them with the
// same `new Date(...)` keeps the subtraction consistent.

/** Minutes in a circadian day (04:00 -> 04:00). */
export const CIRCADIAN_MINUTES = 24 * 60

/** The 04:00 anchor for a bundle, as a Date. */
export function circadianDayStart(dayStartIso: string): Date {
  return new Date(dayStartIso)
}

/** Minutes from the circadian anchor to `ts`. */
export function toCircadianMinutes(ts: string, dayStart: Date): number {
  return (new Date(ts).getTime() - dayStart.getTime()) / 60000
}

/**
 * Circadian minute -> 12-hour wall-clock label for the X-axis ticks and tooltip.
 * Minute 0 maps to the window `anchor`'s wall-clock time, which shifts with the
 * view mode's centering and the manual offset (e.g. 24h-aligned anchors at 04:00,
 * 48h-aligned at 16:00 the prior day, and each -3h step moves it 3h earlier) — so
 * the labels track the data instead of assuming a fixed 04:00 origin.
 *
 * On-the-hour values render as "4 am" / "1 pm" (the axis ticks fall on the hour);
 * off-the-hour values keep the minutes for the crosshair tooltip ("4:30 pm").
 * Midnight is "12 am", noon "12 pm".
 */
export function formatCircadianLabel(minutes: number, anchor: Date): string {
  const base = anchor.getHours() * 60 + anchor.getMinutes()
  const clock = (((base + Math.round(minutes)) % 1440) + 1440) % 1440
  const h24 = Math.floor(clock / 60)
  const m = clock % 60
  const ampm = h24 < 12 ? 'am' : 'pm'
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12
  return m === 0 ? `${h12} ${ampm}` : `${h12}:${String(m).padStart(2, '0')} ${ampm}`
}

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/** A date as local "YYYY-MM-DD". */
function ymd(d: Date): string {
  const y = d.getFullYear()
  const mo = String(d.getMonth() + 1).padStart(2, '0')
  const da = String(d.getDate()).padStart(2, '0')
  return `${y}-${mo}-${da}`
}

/** Short day label, e.g. "Fri". */
export function formatDayShort(date: Date): string {
  return DOW[date.getDay()]
}

/** Long day label, e.g. "Fri 2026-05-29". */
export function formatDayLong(date: Date): string {
  return `${DOW[date.getDay()]} ${ymd(date)}`
}

/**
 * Circadian-minute positions of every local midnight (00:00) strictly inside
 * `(0, maxMinutes)` — the Day Separator marks. Walks local Dates (DST-safe)
 * rather than assuming a fixed 1440-minute spacing. Endpoints are excluded so a
 * separator never lands on the panel border.
 */
export function midnightMinutes(anchor: Date, maxMinutes: number): number[] {
  const out: number[] = []
  const d = new Date(anchor)
  d.setHours(0, 0, 0, 0) // midnight of the anchor's calendar day (may be < anchor)
  for (let i = 0; i < 32; i++) {
    const min = (d.getTime() - anchor.getTime()) / 60000
    if (min >= maxMinutes) break
    if (min > 0) out.push(min)
    d.setDate(d.getDate() + 1)
  }
  return out
}

/** One calendar-day span visible in the window, with its date for labeling. */
export interface DaySegment {
  startMin: number
  endMin: number
  /** the calendar date this span belongs to (taken at its midpoint) */
  date: Date
}

/**
 * Split the window `[0, maxMinutes]` into calendar-day spans at each midnight,
 * for the day/date row drawn under the time axis. Each segment's `date` is the
 * calendar date at its midpoint, so a span's label is unambiguous.
 */
export function daySegments(anchor: Date, maxMinutes: number): DaySegment[] {
  const bounds = [0, ...midnightMinutes(anchor, maxMinutes), maxMinutes]
  const segs: DaySegment[] = []
  for (let i = 0; i < bounds.length - 1; i++) {
    const startMin = bounds[i]
    const endMin = bounds[i + 1]
    if (endMin <= startMin) continue
    const mid = (startMin + endMin) / 2
    segs.push({ startMin, endMin, date: new Date(anchor.getTime() + mid * 60000) })
  }
  return segs
}
