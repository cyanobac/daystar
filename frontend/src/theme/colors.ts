import type { EventKind } from '../viewmodel/events'

// Event-bar colors, shared by the chart bars and the header chips so they stay
// in sync. Workouts (run/walk) are in the orange family, told apart by shade +
// their R/W glyphs.
export const EVENT_COLORS: Record<EventKind, string> = {
  sleep: '#4a69bd', // indigo
  meditation: '#27ae60', // green
  run: '#dd6b20', // orange
  walk: '#ed8936', // lighter orange
}

/** Representative color for the grouped "Workouts" chip. */
export const WORKOUT_CHIP_COLOR = EVENT_COLORS.run

/** A light wash of a color (over white) for chip backgrounds. */
export function tint(color: string, pct = 14): string {
  return `color-mix(in srgb, ${color} ${pct}%, white)`
}
