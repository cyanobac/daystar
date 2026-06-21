import type {
  LineSeriesOption,
  XAXisComponentOption,
  YAXisComponentOption,
} from 'echarts'
import type { ChartChrome } from '../theme/theme'
import type { LineData } from '../viewmodel/series'
import { STAGE_LABELS } from '../viewmodel/hypnogram'

// Pure chart helpers + themed axis/series factories shared by the day view
// (buildDayOption) and the zoom view (buildZoomOption) so the two can't drift.

/** Pad a [min,max] range a little; fall back to a sane default if absent. */
export function axisRange(
  min: number | null,
  max: number | null,
  fallback: [number, number],
): [number, number] {
  if (min == null || max == null) return fallback
  const pad = Math.max(2, Math.round((max - min) * 0.08))
  return [Math.floor(min - pad), Math.ceil(max + pad)]
}

/** Nearest non-null value in a line series within `maxDist` minutes of `x`. */
export function nearestValue(data: LineData, x: number, maxDist = 10): number | null {
  let best: number | null = null
  let bestDist = Infinity
  for (const [t, v] of data) {
    if (v == null) continue
    const dist = Math.abs(t - x)
    if (dist < bestDist) {
      bestDist = dist
      best = v
    }
  }
  return bestDist <= maxDist ? best : null
}

/** Min/max of a line series over points within [lo, hi]; [null,null] if none. */
export function windowMinMax(data: LineData, lo: number, hi: number): [number | null, number | null] {
  let mn = Infinity
  let mx = -Infinity
  for (const [t, v] of data) {
    if (v == null || t < lo || t > hi) continue
    if (v < mn) mn = v
    if (v > mx) mx = v
  }
  return mn === Infinity ? [null, null] : [mn, mx]
}

interface XAxisOpts {
  gridIndex: number
  min: number
  max: number
  interval?: number
  /** label formatter, or omit/false to hide labels */
  label?: ((v: number) => string) | false
  /** set false to suppress the crosshair pointer on this axis */
  pointer?: boolean
}

/** A themed value x-axis (circadian minutes). */
export function xAxisFor(c: ChartChrome, o: XAxisOpts): XAXisComponentOption {
  return {
    type: 'value',
    gridIndex: o.gridIndex,
    min: o.min,
    max: o.max,
    ...(o.interval != null ? { interval: o.interval } : {}),
    axisTick: { show: false },
    axisLine: { lineStyle: { color: c.panelBorder } },
    axisLabel:
      typeof o.label === 'function'
        ? { color: c.axisText, formatter: o.label }
        : { show: false },
    splitLine: { show: true, lineStyle: { color: c.ruler } },
    ...(o.pointer === false ? { axisPointer: { show: false } } : {}),
  }
}

/**
 * Shared style for the grid/lane NAME labels (HR / HRV / Sleep / Events): a
 * point bigger than the default (13 vs 12) and bold, so the lane labels read as
 * pronounced headings rather than blending into the axis tick labels.
 */
export function axisNameStyle(c: ChartChrome) {
  return {
    align: 'right' as const,
    color: c.axisText,
    fontSize: 13,
    fontWeight: 'bold' as const,
  }
}

/** A themed value y-axis (HR / HRV) with a fixed [min,max]. */
export function valueYAxis(
  c: ChartChrome,
  gridIndex: number,
  name: string,
  range: [number, number],
): YAXisComponentOption {
  return {
    type: 'value',
    gridIndex,
    name,
    nameTextStyle: axisNameStyle(c),
    axisLabel: { color: c.axisText },
    // onZero off so the axis (and its name) stays pinned to the grid's left edge.
    // Without it, a zoom window that crosses the 04:00 boundary puts x=0 inside the
    // range and ECharts slides the y-axis — and its name — onto that 04:00 line.
    axisLine: { onZero: false, lineStyle: { color: c.panelBorder } },
    splitLine: { lineStyle: { color: c.ruler } },
    min: range[0],
    max: range[1],
  }
}

/** The hypnogram stage y-axis: code is the y position, 0/5 are unlabeled pads. */
export function stageYAxis(c: ChartChrome, gridIndex: number): YAXisComponentOption {
  return {
    type: 'value',
    gridIndex,
    name: 'Sleep',
    nameTextStyle: axisNameStyle(c),
    axisLabel: { color: c.axisText, formatter: (v: number) => STAGE_LABELS[v] ?? '' },
    // See valueYAxis: pin to the left edge so a boundary-crossing zoom window
    // doesn't slide the axis/name onto the 04:00 (x=0) line.
    axisLine: { onZero: false, lineStyle: { color: c.panelBorder } },
    splitLine: { lineStyle: { color: c.ruler } },
    min: 0,
    max: 5,
    interval: 1,
  }
}

/** A themed line series; `step: 'end'` (hypnogram) otherwise LTTB-sampled. */
export function lineSeries(o: {
  name: string
  xAxisIndex: number
  yAxisIndex: number
  data: LineData
  color: string
  step?: 'end'
}): LineSeriesOption {
  return {
    type: 'line',
    name: o.name,
    xAxisIndex: o.xAxisIndex,
    yAxisIndex: o.yAxisIndex,
    data: o.data,
    showSymbol: false,
    connectNulls: false,
    ...(o.step ? { step: o.step } : { sampling: 'lttb' }),
    lineStyle: { width: 1.5, color: o.color },
    emphasis: { disabled: true },
  }
}
