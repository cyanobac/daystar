import type {
  CustomSeriesRenderItemAPI,
  CustomSeriesRenderItemParams,
  CustomSeriesRenderItemReturn,
  EChartsOption,
} from 'echarts'
import type { BundleResponse } from '../api/client'
import type { Theme } from '../theme/theme'
import type { TimelineEvent } from '../viewmodel/events'
import { buildMergedHr, buildMergedHrv, type LineData } from '../viewmodel/series'
import { buildHypnogram, STAGE_LABELS } from '../viewmodel/hypnogram'
import { toCircadianMinutes, formatCircadianLabel, midnightMinutes } from '../viewmodel/circadian'
import { ZOOM_CHART_HEIGHT } from './buildDayOption'
import {
  axisRange,
  lineSeries,
  nearestValue,
  stageYAxis,
  valueYAxis,
  windowMinMax,
  xAxisFor,
} from './chartShared'
import { lanesForKind, computeLaneGrids, type LaneId } from './zoomLayout'

const MARGIN = { left: 56, right: 24 }

/**
 * Build the ECharts option for the zoom view: the selected event's time window
 * across only the lanes relevant to its kind (sleep → hypnogram/HR/HRV,
 * meditation → HR/HRV, workout → HR), each y-axis autoscaled to the event's own
 * data. Reuses the day-wide series builders and just windows the x-axis.
 */
export function buildZoomOption(
  bundle: BundleResponse,
  event: TimelineEvent,
  theme: Theme,
  anchor: Date,
  height: number = ZOOM_CHART_HEIGHT,
): EChartsOption {
  const c = theme.chart
  const winStart = toCircadianMinutes(event.startTs, anchor)
  const winEnd = toCircadianMinutes(event.endTs, anchor)

  const lanes = lanesForKind(event.kind)
  const grids = computeLaneGrids(lanes.length, height)

  // Per-lane data, kept for the shared tooltip lookup.
  const laneData: { id: LaneId; data: LineData }[] = lanes.map((id) => ({
    id,
    data:
      id === 'hr'
        ? buildMergedHr(bundle, anchor)
        : id === 'hrv'
          ? buildMergedHrv(bundle, anchor)
          : buildHypnogram(bundle, anchor),
  }))

  const grid = grids.map((g) => ({
    left: MARGIN.left,
    right: MARGIN.right,
    top: g.top,
    height: g.height,
    show: true,
    borderColor: c.panelBorder,
    borderWidth: 1,
  }))

  const xAxis = lanes.map((_, i) =>
    xAxisFor(c, {
      gridIndex: i,
      min: winStart,
      max: winEnd,
      // Only the bottom lane shows the clock labels.
      label: i === lanes.length - 1 ? (v: number) => formatCircadianLabel(v, anchor) : false,
    }),
  )

  const yAxis = laneData.map(({ id, data }, i) => {
    if (id === 'hypno') return stageYAxis(c, i)
    const [lo, hi] = windowMinMax(data, winStart, winEnd)
    const fallback: [number, number] = id === 'hr' ? [40, 120] : [0, 100]
    return valueYAxis(c, i, id === 'hr' ? 'HR' : 'HRV', axisRange(lo, hi, fallback))
  })

  const series = laneData.map(({ id, data }, i) =>
    lineSeries({
      name: id === 'hr' ? 'HR' : id === 'hrv' ? 'HRV' : 'Sleep',
      xAxisIndex: i,
      yAxisIndex: i,
      data,
      color: id === 'hr' ? c.hrLine : id === 'hrv' ? c.hrvLine : theme.event.sleep,
      ...(id === 'hypno' ? { step: 'end' as const } : {}),
    }),
  )

  // Day Separators for any midnight inside the zoomed window (e.g. a sleep that
  // crosses midnight): one continuous full-height line spanning all lanes and the
  // gaps between them — mirrors the day view.
  const sepTop = grids[0].top
  const sepBottom = grids[grids.length - 1].top + grids[grids.length - 1].height
  const separatorData = midnightMinutes(anchor, winEnd)
    .filter((m) => m > winStart)
    .map((m) => ({ value: [m, m] }))
  const renderDaySeparator = (
    _params: CustomSeriesRenderItemParams,
    api: CustomSeriesRenderItemAPI,
  ): CustomSeriesRenderItemReturn => {
    const x = api.coord([api.value(0) as number, 0])[0]
    return {
      type: 'rect',
      shape: { x: x - 1, y: sepTop, width: 2, height: sepBottom - sepTop },
      style: { fill: c.daySeparator },
    } as unknown as CustomSeriesRenderItemReturn
  }
  const separatorSeries = [
    {
      type: 'custom' as const,
      name: 'DaySeparator',
      xAxisIndex: 0,
      yAxisIndex: 0,
      data: separatorData,
      renderItem: renderDaySeparator,
      silent: true,
      z: 4,
    },
  ]

  return {
    animation: false,
    grid,
    xAxis,
    yAxis,
    axisPointer: { link: [{ xAxisIndex: 'all' }], snap: true },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line' },
      backgroundColor: c.tooltipBg,
      borderColor: c.tooltipBorder,
      textStyle: { color: c.tooltipText },
      formatter: (params) => {
        const p = Array.isArray(params) ? params[0] : params
        const x = p.axisValue as number
        const lines = [formatCircadianLabel(x, anchor)]
        for (const { id, data } of laneData) {
          if (id === 'hypno') {
            const s = nearestValue(data, x, 5)
            if (s != null) lines.push(`Sleep: ${STAGE_LABELS[s] ?? '—'}`)
          } else {
            const v = nearestValue(data, x)
            const unit = id === 'hr' ? 'bpm' : 'ms'
            lines.push(`${id.toUpperCase()}: ${v == null ? '—' : `${Math.round(v)} ${unit}`}`)
          }
        }
        return lines.join('<br/>')
      },
    },
    series: [...series, ...separatorSeries],
  }
}
