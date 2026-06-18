// Pure core for the view-mode + anchor-offset features. The day view can show a
// 24h / 36h / 48h window, centered on the selected circadian day, and slid earlier
// or later by an integer hour offset. Everything the chart needs is derived here:
// the window width (minutes), the effective anchor (the Date that maps to
// circadian-minute 0), and the set of circadian dates the window spans.
//
// All timestamps are naive-local ISO strings, parsed with `new Date(...)` (local),
// matching the rest of the view-model.

export type ViewMode = '24h' | '36h' | '48h'

/** The render-facing window spec threaded to the chart builders. */
export interface ViewWindow {
  /** the Date that maps to circadian-minute 0 */
  anchor: Date
  /** x-axis width in circadian minutes (1440 / 2160 / 2880) */
  minutes: number
}

/** X-axis width for a view mode, in circadian minutes. */
export function windowMinutes(mode: ViewMode): number {
  return mode === '24h' ? 1440 : mode === '36h' ? 2160 : 2880
}

/**
 * The centering shift (minutes) for a mode: the extra width beyond 24h is split
 * evenly before and after the selected day, so its 04:00→04:00 span stays
 * centered. 24h → 0, 36h → -360 (-6h), 48h → -720 (-12h).
 */
export function centeringOffsetMin(mode: ViewMode): number {
  return (1440 - windowMinutes(mode)) / 2
}

/** Offset steps are ±3h; clamp the accumulated offset to ±12h. */
export function clampOffsetHours(hours: number): number {
  return Math.max(-12, Math.min(12, hours))
}

/**
 * The effective anchor for the window: the selected day's 04:00 shifted by the
 * centering offset (for 36/48h) plus the user's manual offset. This Date maps to
 * circadian-minute 0; all series/events are converted relative to it.
 */
export function effectiveAnchor(dayStartIso: string, mode: ViewMode, offsetHours: number): Date {
  const base = new Date(dayStartIso).getTime()
  const shiftMin = centeringOffsetMin(mode) + offsetHours * 60
  return new Date(base + shiftMin * 60000)
}

function ymd(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** The circadian date (YYYY-MM-DD) an instant belongs to: anything before 04:00
 * belongs to the previous calendar day (mirrors core/circadian.py). */
function circadianDateOf(t: Date): string {
  return ymd(new Date(t.getTime() - 4 * 3600000))
}

/** Step a YYYY-MM-DD string by `n` days (noon-anchored to dodge DST edges). */
function addDays(date: string, n: number): string {
  const d = new Date(`${date}T12:00:00`)
  d.setDate(d.getDate() + n)
  return ymd(d)
}

/**
 * The ordered circadian dates whose 04:00→04:00 span intersects the window for a
 * given selected day / mode / offset. The common 24h, offset-0 case returns just
 * `[date]`; widening or offsetting pulls in neighbors. The caller intersects this
 * with the /days index, so missing (gap) days are simply skipped.
 */
export function windowDates(date: string, mode: ViewMode, offsetHours: number): string[] {
  const anchor = effectiveAnchor(`${date}T04:00:00`, mode, offsetHours)
  const endMs = anchor.getTime() + windowMinutes(mode) * 60000
  const dates: string[] = []
  // Start at the circadian day containing the anchor and walk forward while a
  // day's start (its 04:00) still falls before the window end.
  let cursor = circadianDateOf(anchor)
  for (let i = 0; i < 10; i++) {
    const dayStartMs = new Date(`${cursor}T04:00:00`).getTime()
    if (dayStartMs >= endMs) break
    dates.push(cursor)
    cursor = addDays(cursor, 1)
  }
  return dates
}
