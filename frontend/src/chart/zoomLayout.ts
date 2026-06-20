import type { EventKind } from '../viewmodel/events'

// Pure layout math for the zoom view: which lanes an event kind shows, and how
// to stack N lanes so they fill the same total height as the day view.

export type LaneId = 'hypno' | 'hr' | 'hrv'

/** Lanes (top→bottom) shown when zoomed into an event of the given kind. */
export function lanesForKind(kind: EventKind): LaneId[] {
  switch (kind) {
    case 'sleep':
      return ['hypno', 'hr', 'hrv']
    case 'meditation':
      return ['hr', 'hrv']
    case 'run':
    case 'walk':
      return ['hr']
    // work/food/coffee are hover-only (never zoomed); listed for exhaustiveness.
    case 'work':
    case 'food':
    case 'coffee':
      return []
  }
}

export interface LaneGrid {
  top: number
  height: number
}

// Same margins as the day view so the chart card doesn't change size on zoom.
const TOP = 28
const BOTTOM_GUTTER = 38 // bottom lane's time labels
const GAP = 40 // between lanes

/** Stack `n` equal lanes filling `totalHeight` with the day-view margins. */
export function computeLaneGrids(n: number, totalHeight: number): LaneGrid[] {
  const avail = totalHeight - TOP - BOTTOM_GUTTER - GAP * (n - 1)
  const height = Math.floor(avail / n)
  const grids: LaneGrid[] = []
  for (let i = 0; i < n; i++) {
    grids.push({ top: TOP + i * (height + GAP), height })
  }
  return grids
}
