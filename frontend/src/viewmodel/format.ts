// Display-only formatting helpers (no chart/view-model math; that lands in M2+).

/** "2026-02-26" -> "Thu, Feb 26, 2026". Parsed as a local date (no TZ shift). */
export function formatDayTitle(day: string): string {
  const [y, m, d] = day.split('-').map(Number)
  const weekday = new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: 'short' })
  // Short weekday + the ISO date we already have, e.g. "Sat 2026-02-28".
  return `${weekday} ${day}`
}

/** Minutes -> "7h 32m" / "45m". Returns "—" for null/undefined. */
export function formatMinutes(min: number | null | undefined): string {
  if (min == null) return '—'
  const h = Math.floor(min / 60)
  const m = Math.round(min % 60)
  return h > 0 ? `${h}h ${m}m` : `${m}m`
}

/** Minutes -> zero-padded "HH:MM" (e.g. 475 -> "07:55"). "—" for null. */
export function formatHoursMinutes(min: number | null | undefined): string {
  if (min == null) return '—'
  const h = Math.floor(min / 60)
  const m = Math.round(min % 60)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

/** "restored" -> "Restored". Returns "—" for null/undefined. */
export function titleCase(s: string | null | undefined): string {
  if (!s) return '—'
  return s.charAt(0).toUpperCase() + s.slice(1)
}
