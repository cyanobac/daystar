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
 * Circadian minute -> wall-clock "HH:MM". Minute 0 is 04:00; 1440 wraps back to
 * 04:00. Used for the X-axis tick labels.
 */
export function formatCircadianLabel(minutes: number): string {
  const clock = (((240 + Math.round(minutes)) % 1440) + 1440) % 1440
  const h = Math.floor(clock / 60)
  const m = clock % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}
