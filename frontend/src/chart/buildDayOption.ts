import type {
  CustomSeriesRenderItemAPI,
  CustomSeriesRenderItemParams,
  CustomSeriesRenderItemReturn,
  EChartsOption,
} from 'echarts'
import type { BundleResponse } from '../api/client'
import type { Theme } from '../theme/theme'
import { buildMergedHr, buildMergedHrv, type LineData } from '../viewmodel/series'
import { buildTimelineEvents } from '../viewmodel/events'
import type { EventDetail } from '../viewmodel/eventDetails'
import { buildStressIntervals } from '../viewmodel/stress'
import { buildHypnogram, STAGE_LABELS } from '../viewmodel/hypnogram'
import { CIRCADIAN_MINUTES, formatCircadianLabel } from '../viewmodel/circadian'
import { titleCase } from '../viewmodel/format'

const EVENT_BAR_HEIGHT = 16

/** Render an event's detail (title + rows) as tooltip HTML. */
function eventTooltipHtml(detail: EventDetail): string {
  const head = `<div style="font-weight:600;margin-bottom:3px">${detail.title}</div>`
  const body = detail.rows
    .map((r) => `<span style="opacity:0.7">${r.label}:</span> ${r.value}`)
    .join('<br/>')
  return head + body
}

// Vertical layout (pixels). Lanes share the circadian X-axis; only the bottom
// (events) lane shows time labels. The hypnogram sits above HR at half its
// height (grid index 3 — appended so the existing HR/HRV/events indices hold).
const LAYOUT = {
  left: 56,
  right: 24,
  hypno: { top: 28, height: 65 }, // half HR height; ends 93
  hr: { top: 133, height: 130 }, // 40px gap above; ends 263
  hrv: { top: 305, height: 110 }, // 42px gap above; ends 415
  events: { top: 455, height: 38 }, // 40px gap above
}
/** Total chart height the grids need, incl. bottom label gutter. */
export const CHART_HEIGHT = LAYOUT.events.top + LAYOUT.events.height + 38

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
 * Build the ECharts option for the day view. M4: HR + HRV line lanes plus an
 * events lane of overlapping precedence-ordered bars, all on the shared
 * circadian X-axis with a linked crosshair and an events-aware tooltip.
 */
export function buildDayOption(bundle: BundleResponse, theme: Theme): EChartsOption {
  const c = theme.chart
  const hrData = buildMergedHr(bundle)
  const hrvData = buildMergedHrv(bundle)
  const hypnoData = buildHypnogram(bundle)
  const events = buildTimelineEvents(bundle)
  const stress = buildStressIntervals(bundle)
  const phys = bundle.summary.physiology
  const [hrMin, hrMax] = axisRange(phys.hr.min, phys.hr.max, [40, 120])
  const [hrvMin, hrvMax] = axisRange(phys.hrv.min, phys.hrv.max, [0, 100])

  const sharedXAxis = {
    type: 'value' as const,
    min: 0,
    max: CIRCADIAN_MINUTES,
    interval: 180, // 3-hour rulers
    axisTick: { show: false },
    axisLine: { lineStyle: { color: c.panelBorder } },
    axisLabel: { color: c.axisText },
    splitLine: { show: true, lineStyle: { color: c.ruler } },
  }
  const hiddenValueAxis = (gridIndex: number, name: string) => ({
    type: 'value' as const,
    gridIndex,
    name,
    nameTextStyle: { align: 'right' as const, color: c.axisText },
    min: 0,
    max: 1,
    axisLabel: { show: false },
    axisLine: { show: false },
    axisTick: { show: false },
    splitLine: { show: false },
  })

  // Each event is a precedence-ordered bar. value = [start, end, glyph]; the
  // bar color rides on itemStyle so api.style() picks it up in renderItem.
  const eventData = events.map((e) => ({
    value: [e.start, e.end, e.glyph ?? ''],
    itemStyle: { color: theme.event[e.kind] },
  }))

  const renderEventBar = (
    params: CustomSeriesRenderItemParams,
    api: CustomSeriesRenderItemAPI,
  ): CustomSeriesRenderItemReturn => {
    const start = api.value(0) as number
    const end = api.value(1) as number
    const glyph = api.value(2) as string
    const x0 = api.coord([start, 0])[0]
    const x1 = api.coord([end, 0])[0]
    const cs = params.coordSys as unknown as { y: number; height: number }
    const y = cs.y + cs.height / 2 - EVENT_BAR_HEIGHT / 2
    const width = Math.max(1, x1 - x0)

    const children: Record<string, unknown>[] = [
      {
        type: 'rect',
        shape: { x: x0, y, width, height: EVENT_BAR_HEIGHT, r: 3 },
        style: api.style(),
      },
    ]
    if (glyph && width > 12) {
      children.push({
        type: 'text',
        style: {
          text: glyph,
          x: (x0 + x1) / 2,
          y: cs.y + cs.height / 2,
          textAlign: 'center',
          textVerticalAlign: 'middle',
          fill: c.glyphText,
          fontSize: 11,
          fontWeight: 'bold',
        },
      })
    }
    return { type: 'group', children } as unknown as CustomSeriesRenderItemReturn
  }

  // Stress bands: full-height pastel rects behind a lane, one per grid.
  const stressData = stress.map((s) => ({
    value: [s.start, s.end],
    itemStyle: { color: theme.stress[s.zone] },
  }))
  const renderStressBand = (
    params: CustomSeriesRenderItemParams,
    api: CustomSeriesRenderItemAPI,
  ): CustomSeriesRenderItemReturn => {
    const x0 = api.coord([api.value(0) as number, 0])[0]
    const x1 = api.coord([api.value(1) as number, 0])[0]
    const cs = params.coordSys as unknown as { y: number; height: number }
    return {
      type: 'rect',
      shape: { x: x0, y: cs.y, width: Math.max(0.5, x1 - x0), height: cs.height },
      style: api.style(),
    } as unknown as CustomSeriesRenderItemReturn
  }
  const stressSeries = (xAxisIndex: number, yAxisIndex: number) =>
    ({
      type: 'custom' as const,
      name: 'Stress',
      xAxisIndex,
      yAxisIndex,
      data: stressData,
      renderItem: renderStressBand,
      silent: true,
      z: 0, // behind the line series
    }) as const

  return {
    animation: false,
    grid: [LAYOUT.hr, LAYOUT.hrv, LAYOUT.events, LAYOUT.hypno].map((g) => ({
      left: LAYOUT.left,
      right: LAYOUT.right,
      top: g.top,
      height: g.height,
      show: true, // thin border around each panel
      borderColor: c.panelBorder,
      borderWidth: 1,
    })),
    xAxis: [
      { ...sharedXAxis, gridIndex: 0, axisLabel: { show: false } },
      { ...sharedXAxis, gridIndex: 1, axisLabel: { show: false } },
      {
        ...sharedXAxis,
        gridIndex: 2,
        axisLabel: { color: c.axisText, formatter: (v: number) => formatCircadianLabel(v) },
        // Events lane is decoupled: no shared crosshair, its own item tooltip.
        axisPointer: { show: false },
      },
      { ...sharedXAxis, gridIndex: 3, axisLabel: { show: false } },
    ],
    yAxis: [
      {
        type: 'value',
        gridIndex: 0,
        name: 'HR',
        nameTextStyle: { align: 'right', color: c.axisText },
        axisLabel: { color: c.axisText },
        axisLine: { lineStyle: { color: c.panelBorder } },
        splitLine: { lineStyle: { color: c.ruler } },
        min: hrMin,
        max: hrMax,
      },
      {
        type: 'value',
        gridIndex: 1,
        name: 'HRV',
        nameTextStyle: { align: 'right', color: c.axisText },
        axisLabel: { color: c.axisText },
        axisLine: { lineStyle: { color: c.panelBorder } },
        splitLine: { lineStyle: { color: c.ruler } },
        min: hrvMin,
        max: hrvMax,
      },
      hiddenValueAxis(2, 'Events'),
      {
        type: 'value',
        gridIndex: 3,
        name: 'Sleep',
        nameTextStyle: { align: 'right', color: c.axisText },
        // Stage code is the y position (4=awake on top … 1=deep at bottom); 0/5
        // are padding rows with no label so the line never rides the border.
        axisLabel: { color: c.axisText, formatter: (v: number) => STAGE_LABELS[v] ?? '' },
        axisLine: { lineStyle: { color: c.panelBorder } },
        splitLine: { lineStyle: { color: c.ruler } },
        min: 0,
        max: 5,
        interval: 1,
      },
    ],
    axisPointer: {
      // Link the data lanes only (HR=0, HRV=1, hypnogram=3); the events lane (2)
      // is intentionally left out so it doesn't share the crosshair.
      link: [{ xAxisIndex: [0, 1, 3] }],
      snap: true,
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line' },
      backgroundColor: c.tooltipBg,
      borderColor: c.tooltipBorder,
      textStyle: { color: c.tooltipText },
      formatter: (params) => {
        const p = Array.isArray(params) ? params[0] : params
        const x = p.axisValue as number
        const hr = nearestValue(hrData, x)
        const hrv = nearestValue(hrvData, x)
        const fmt = (v: number | null, unit: string) => (v == null ? '—' : `${Math.round(v)} ${unit}`)
        const lines = [formatCircadianLabel(x), `HR: ${fmt(hr, 'bpm')}`, `HRV: ${fmt(hrv, 'ms')}`]
        const stage = nearestValue(hypnoData, x, 5)
        if (stage != null) lines.push(`Sleep: ${STAGE_LABELS[stage] ?? '—'}`)
        const zone = stress.find((s) => x >= s.start && x <= s.end)?.zone
        if (zone) lines.push(`Stress: ${titleCase(zone)}`)
        for (const e of events) {
          if (x >= e.start && x <= e.end) lines.push(`${e.label}: ${e.startClock}–${e.endClock}`)
        }
        return lines.join('<br/>')
      },
    },
    series: [
      // Background stress shading behind the data lanes (drawn first).
      stressSeries(0, 0),
      stressSeries(1, 1),
      stressSeries(3, 3),
      {
        type: 'line',
        name: 'Sleep',
        xAxisIndex: 3,
        yAxisIndex: 3,
        data: hypnoData,
        step: 'end', // each stage holds until the next epoch
        showSymbol: false,
        connectNulls: false,
        lineStyle: { width: 1.5, color: theme.event.sleep },
        emphasis: { disabled: true },
      },
      {
        type: 'line',
        name: 'HR',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: hrData,
        showSymbol: false,
        connectNulls: false,
        sampling: 'lttb',
        lineStyle: { width: 1.5, color: c.hrLine },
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
        lineStyle: { width: 1.5, color: c.hrvLine },
        emphasis: { disabled: true },
      },
      {
        type: 'custom',
        name: 'Events',
        xAxisIndex: 2,
        yAxisIndex: 2,
        data: eventData,
        renderItem: renderEventBar,
        // Per-event detail tooltip, decoupled from the shared axis tooltip.
        // Overlapping bars resolve to the topmost (highest precedence) one.
        tooltip: {
          trigger: 'item',
          formatter: (p) => {
            const e = events[(p as { dataIndex: number }).dataIndex]
            return e ? eventTooltipHtml(e.detail) : ''
          },
        },
      },
    ],
  }
}
