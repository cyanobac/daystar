import type { EventKind } from '../viewmodel/events'

// The single source of truth for color in the app. The CSS layer is themed via
// the `data-theme` attribute + CSS variables (see index.css), but ECharts cannot
// read CSS variables, so the chart/components consume this resolved object. The
// view-model stays theme-agnostic (returns `kind`/`zone` ids); color is applied
// here.

export type ThemeMode = 'light' | 'dark'

export interface ChartChrome {
  hrLine: string
  hrvLine: string
  ruler: string // grid split lines (3h rulers)
  daySeparator: string // heavier vertical line at each midnight (Day Separator)
  panelBorder: string // thin border around each grid
  axisText: string // axis labels + names
  tooltipBg: string
  tooltipText: string
  tooltipBorder: string
  glyphText: string // R/W glyphs drawn on event bars
  containerBorder: string // the chart card border
}

export interface Theme {
  mode: ThemeMode
  /** Event-bar accents, shared by chart bars and the summary chips. */
  event: Record<EventKind, string>
  /** Notes chip accent (notes aren't on the events lane, so not an EventKind). */
  note: string
  /** Stress zone band fills (keys match KNOWN_STRESS_ZONES in viewmodel/stress). */
  stress: Record<string, string>
  /** ECharts chrome that has no access to CSS variables. */
  chart: ChartChrome
}

// Light theme — today's exact values, so light mode is pixel-identical to Phase 1.
export const lightTheme: Theme = {
  mode: 'light',
  event: {
    sleep: '#4a69bd', // indigo
    meditation: '#27ae60', // green
    run: '#dd6b20', // orange
    walk: '#ed8936', // lighter orange
    work: '#607d8b', // slate (lowest-precedence background bar)
    food: '#9b59b6', // amethyst (F marker)
    coffee: '#795548', // brown (C marker)
  },
  note: '#16a085', // teal (Notes chip)
  stress: {
    restored: '#cdcde7', // blue
    relaxed: '#f0e8ff', // purple
    engaged: '#e8f5e8', // green
    stressed: '#fff8dc', // cornsilk
  },
  chart: {
    hrLine: '#c0392b',
    hrvLine: '#2980b9',
    ruler: '#eee',
    daySeparator: '#9aa0a8', // mid-gray divider, heavier than the 3h rulers
    panelBorder: '#ddd',
    axisText: '#6e7079', // ECharts' default axis text color
    tooltipBg: '#fff',
    tooltipText: '#1a1a1a',
    tooltipBorder: '#ccc',
    glyphText: '#fff',
    containerBorder: '#888',
  },
}

// Dark theme — accents brightened/deepened for legibility on a dark surface.
export const darkTheme: Theme = {
  mode: 'dark',
  // Event accents reuse the light-mode values — the brightened variants read too
  // hot on a dark surface, and these saturated colors hold up fine on dark.
  event: lightTheme.event,
  note: lightTheme.note,
  stress: {
    restored: '#383d4d', // muted slate-blue
    relaxed: '#3b3849', // muted slate-purple
    engaged: '#313e37', // muted slate-green
    stressed: '#42402d', // muted olive
  },
  chart: {
    hrLine: '#ff6b5e',
    hrvLine: '#5aa9e6',
    ruler: '#26262a', // dim neutral grey grid lines
    daySeparator: '#5c5c66', // brighter divider, heavier than the 3h rulers
    panelBorder: '#3a3a40',
    axisText: '#9a98a4',
    tooltipBg: '#26262b',
    tooltipText: '#ededf0',
    tooltipBorder: '#3a3a40',
    glyphText: '#13131a',
    containerBorder: '#3a3a40',
  },
}

export const themeFor = (mode: ThemeMode): Theme => (mode === 'dark' ? darkTheme : lightTheme)
