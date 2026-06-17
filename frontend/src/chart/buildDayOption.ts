import type { EChartsOption } from 'echarts'
import type { BundleResponse } from '../api/client'
import { buildMergedHr, buildMergedHrv, type LineData } from '../viewmodel/series'
import { CIRCADIAN_MINUTES, formatCircadianLabel } from '../viewmodel/circadian'

const HR_COLOR = '#c0392b'
const HRV_COLOR = '#2980b9'
const RULER_COLOR = '#eee'

// Vertical layout (pixels). Lanes share the circadian X-axis; only the bottom
// lane shows time labels. Events/stress lanes are added in later milestones.
const LAYOUT = {
  left: 56,
  right: 24,
  hr: { top: 28, height: 150 },
  hrv: { top: 28 + 150 + 30, height: 130 },
}
/** Total chart height the grids need, incl. bottom label gutter. */
export const CHART_HEIGHT = LAYOUT.hrv.top + LAYOUT.hrv.height + 40

/** Pad a [min,max] range a little; fall back to a sane default if absent. */
function axisRange(
  min: number | null,
  max: number | null,
  fallback: [number, number],
): [number, number] {
  if (min == null || max == null) return fallback
  const pad = Math.max(2, Math.round((max - min) * 0.08))
  return [Math.floor(min - pad), Math.ceil(max + pad)]
}

/** Nearest non-null value in a line series within `maxDist` minutes of `x`. */
function nearestValue(data: LineData, x: number, maxDist = 10): number | null {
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

/**
 * Build the ECharts option for the day view. M3: stacked HR + HRV lanes on the
 * shared circadian X-axis, a linked crosshair, and a combined tooltip.
 */
export function buildDayOption(bundle: BundleResponse): EChartsOption {
  const hrData = buildMergedHr(bundle)
  const hrvData = buildMergedHrv(bundle)
  const phys = bundle.summary.physiology
  const [hrMin, hrMax] = axisRange(phys.hr.min, phys.hr.max, [40, 120])
  const [hrvMin, hrvMax] = axisRange(phys.hrv.min, phys.hrv.max, [0, 100])

  const sharedXAxis = {
    type: 'value' as const,
    min: 0,
    max: CIRCADIAN_MINUTES,
    interval: 180, // 3-hour rulers
    axisTick: { show: false },
    splitLine: { show: true, lineStyle: { color: RULER_COLOR } },
  }

  return {
    animation: false,
    grid: [
      { left: LAYOUT.left, right: LAYOUT.right, top: LAYOUT.hr.top, height: LAYOUT.hr.height },
      { left: LAYOUT.left, right: LAYOUT.right, top: LAYOUT.hrv.top, height: LAYOUT.hrv.height },
    ],
    xAxis: [
      // HR lane: rulers but no time labels (the bottom lane carries them).
      { ...sharedXAxis, gridIndex: 0, axisLabel: { show: false } },
      // HRV lane: rulers + wall-clock labels.
      {
        ...sharedXAxis,
        gridIndex: 1,
        axisLabel: { formatter: (v: number) => formatCircadianLabel(v) },
      },
    ],
    yAxis: [
      { type: 'value', gridIndex: 0, name: 'HR', nameTextStyle: { align: 'right' }, min: hrMin, max: hrMax },
      { type: 'value', gridIndex: 1, name: 'HRV', nameTextStyle: { align: 'right' }, min: hrvMin, max: hrvMax },
    ],
    axisPointer: {
      link: [{ xAxisIndex: 'all' }],
      snap: true,
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line' },
      formatter: (params) => {
        const p = Array.isArray(params) ? params[0] : params
        const x = p.axisValue as number
        const hr = nearestValue(hrData, x)
        const hrv = nearestValue(hrvData, x)
        const fmt = (v: number | null, unit: string) => (v == null ? '—' : `${Math.round(v)} ${unit}`)
        return [
          formatCircadianLabel(x),
          `HR: ${fmt(hr, 'bpm')}`,
          `HRV: ${fmt(hrv, 'ms')}`,
        ].join('<br/>')
      },
    },
    series: [
      {
        type: 'line',
        name: 'HR',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: hrData,
        showSymbol: false,
        connectNulls: false,
        sampling: 'lttb',
        lineStyle: { width: 1.5, color: HR_COLOR },
        emphasis: { disabled: true },
      },
      {
        type: 'line',
        name: 'HRV',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: hrvData,
        showSymbol: false,
        connectNulls: false,
        sampling: 'lttb',
        lineStyle: { width: 1.5, color: HRV_COLOR },
        emphasis: { disabled: true },
      },
    ],
  }
}
