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
 * Circadian minute -> wall-clock "HH:MM" for the X-axis ticks and tooltip.
 * Minute 0 maps to the window `anchor`'s wall-clock time, which shifts with the
 * view mode's centering and the manual offset (e.g. 24h-aligned anchors at 04:00,
 * 48h-aligned at 16:00 the prior day, and each -3h step moves it 3h earlier) — so
 * the labels track the data instead of assuming a fixed 04:00 origin.
 */
export function formatCircadianLabel(minutes: number, anchor: Date): string {
  const base = anchor.getHours() * 60 + anchor.getMinutes()
  const clock = (((base + Math.round(minutes)) % 1440) + 1440) % 1440
  const h = Math.floor(clock / 60)
  const m = clock % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}
