import type {
  CustomSeriesRenderItemAPI,
  CustomSeriesRenderItemParams,
  CustomSeriesRenderItemReturn,
  EChartsOption,
} from 'echarts'
import type { BundleResponse } from '../api/client'
import type { Theme } from '../theme/theme'
import { buildMergedHr, buildMergedHrv } from '../viewmodel/series'
import type { FoodMarker, NoteMarker, TimelineEvent } from '../viewmodel/events'
import type { EventDetail } from '../viewmodel/eventDetails'
import { buildStressIntervals } from '../viewmodel/stress'
import { buildHypnogram, STAGE_LABELS } from '../viewmodel/hypnogram'
import {
  daySegments,
  formatCircadianLabel,
  formatDayLong,
  formatDayShort,
  midnightMinutes,
} from '../viewmodel/circadian'
import type { ViewWindow } from '../state/viewWindow'
import { titleCase } from '../viewmodel/format'
import {
  axisNameStyle,
  axisRange,
  lineSeries,
  nearestValue,
  stageYAxis,
  valueYAxis,
  xAxisFor,
} from './chartShared'

const EVENT_BAR_HEIGHT = 16
// Food/coffee glyph chips live in a thin strip at the TOP of the events lane,
// above the bars; the bars occupy the area below the strip.
const MARKER_STRIP_H = 18
const MARKER_CHIP_W = 14
const MARKER_CHIP_H = 14

// Constrain the detail tooltips (work bars + food/coffee markers, and the other
// events) to ~40 chars so long details/notes wrap and the block grows taller
// rather than ever-wider. Work and Food share this width.
const DETAIL_TOOLTIP_CSS = 'max-width: 40ch; white-space: normal; word-break: break-word;'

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
  events: { top: 455, height: 52 }, // 40px gap above; taller for the marker strip
}
/**
 * Baseline height the LAYOUT pixel offsets are tuned for. The chart fills its
 * (viewport-driven) container; we scale the LAYOUT uniformly to that container's
 * height, so this is the fallback when no measured height is available yet.
 */
export const CHART_HEIGHT = LAYOUT.events.top + LAYOUT.events.height + 64

/** Zoom-view fallback height; the zoom builder also takes a measured height. */
export const ZOOM_CHART_HEIGHT = CHART_HEIGHT + 70

type Lane = { top: number; height: number }

// Baseline structural whitespace derived from LAYOUT (top→bottom): the top
// margin, the three inter-grid gaps, and the bottom margin (which holds the
// time-axis + day/date row). Lanes stack hypno → hr → hrv → events.
const TOP_MARGIN = LAYOUT.hypno.top
const GAP_HYPNO_HR = LAYOUT.hr.top - (LAYOUT.hypno.top + LAYOUT.hypno.height)
const GAP_HR_HRV = LAYOUT.hrv.top - (LAYOUT.hr.top + LAYOUT.hr.height)
const GAP_HRV_EVENTS = LAYOUT.events.top - (LAYOUT.hrv.top + LAYOUT.hrv.height)
const BOTTOM_MARGIN = CHART_HEIGHT - (LAYOUT.events.top + LAYOUT.events.height)
const BASE_LANE_HEIGHT =
  LAYOUT.hypno.height + LAYOUT.hr.height + LAYOUT.hrv.height + LAYOUT.events.height

// Floors so the bold grid name labels never collide with the lane above when the
// viewport shrinks: keep a few pixels in every inter-grid gap (and enough bottom
// margin for the time + day/date rows). The lane heights absorb the difference.
const MIN_GAP = 20
const MIN_TOP = 20
const MIN_BOTTOM = 52

/**
 * Lay out the four lanes to fill `height`. Whitespace (top/bottom margins + the
 * three inter-grid gaps) scales with the height but is clamped to a minimum, so
 * the gaps can't shrink to where the lane name labels overlap the axis labels of
 * the lane above; the remaining height is split across the lanes in their
 * baseline proportions. At the baseline height this reproduces LAYOUT exactly.
 */
function scaleLanes(height: number): Record<'hypno' | 'hr' | 'hrv' | 'events', Lane> {
  const s = height / CHART_HEIGHT
  const top = Math.max(MIN_TOP, Math.round(TOP_MARGIN * s))
  const gap1 = Math.max(MIN_GAP, Math.round(GAP_HYPNO_HR * s))
  const gap2 = Math.max(MIN_GAP, Math.round(GAP_HR_HRV * s))
  const gap3 = Math.max(MIN_GAP, Math.round(GAP_HRV_EVENTS * s))
  const bottom = Math.max(MIN_BOTTOM, Math.round(BOTTOM_MARGIN * s))

  const avail = Math.max(0, height - top - gap1 - gap2 - gap3 - bottom)
  const hs = avail / BASE_LANE_HEIGHT
  const hypnoH = Math.round(LAYOUT.hypno.height * hs)
  const hrH = Math.round(LAYOUT.hr.height * hs)
  const hrvH = Math.round(LAYOUT.hrv.height * hs)
  const eventsH = Math.round(LAYOUT.events.height * hs)

  const hrTop = top + hypnoH + gap1
  const hrvTop = hrTop + hrH + gap2
  const eventsTop = hrvTop + hrvH + gap3
  return {
    hypno: { top, height: hypnoH },
    hr: { top: hrTop, height: hrH },
    hrv: { top: hrvTop, height: hrvH },
    events: { top: eventsTop, height: eventsH },
  }
}

/**
 * Build the ECharts option for the day view: HR + HRV line lanes, a hypnogram
 * lane, and an events lane of overlapping precedence-ordered bars, all on the
 * shared circadian X-axis with a linked crosshair. `events` is passed in so the
 * caller (DayTimeline) can map an event click back to the same array.
 */
export function buildDayOption(
  bundle: BundleResponse,
  theme: Theme,
  events: TimelineEvent[],
  markers: FoodMarker[],
  noteMarkers: NoteMarker[],
  window: ViewWindow,
  height: number = CHART_HEIGHT,
): EChartsOption {
  const c = theme.chart
  const lanes = scaleLanes(height)
  const { anchor, minutes: xMax } = window
  const hrData = buildMergedHr(bundle, anchor)
  const hrvData = buildMergedHrv(bundle, anchor)
  const hypnoData = buildHypnogram(bundle, anchor)
  const stress = buildStressIntervals(bundle, anchor, xMax)
  const phys = bundle.summary.physiology
  const [hrMin, hrMax] = axisRange(phys.hr.min, phys.hr.max, [40, 120])
  const [hrvMin, hrvMax] = axisRange(phys.hrv.min, phys.hrv.max, [0, 100])

  const hiddenValueAxis = (gridIndex: number, name: string) => ({
    type: 'value' as const,
    gridIndex,
    name,
    nameTextStyle: axisNameStyle(c),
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
    // Bars sit in the lane below the top marker strip, centered in that band.
    const barTop = cs.y + MARKER_STRIP_H
    const barBandH = cs.height - MARKER_STRIP_H
    const y = barTop + barBandH / 2 - EVENT_BAR_HEIGHT / 2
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
          y: y + EVENT_BAR_HEIGHT / 2,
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

  // Food/coffee/note glyphs: one data item per glyph (so each is individually
  // clickable), drawn as a small colored chip in the top marker strip. Items in a
  // group share an anchor and are staggered side-by-side via slot/slots. The
  // glyph's LEFT EDGE sits at its start time (slot 0), with later members tiled to
  // the right.
  type GlyphChip = { atMin: number; slot: number; glyph: string }
  const glyphData = (items: GlyphChip[]) => items.map((m) => ({ value: [m.atMin, m.atMin] }))
  const makeGlyphRenderer =
    (items: GlyphChip[], fillOf: (i: number) => string) =>
    (
      params: CustomSeriesRenderItemParams,
      api: CustomSeriesRenderItemAPI,
    ): CustomSeriesRenderItemReturn => {
      const m = items[params.dataIndex]
      if (!m) return { type: 'group', children: [] } as unknown as CustomSeriesRenderItemReturn
      const cx = api.coord([api.value(0) as number, 0])[0]
      const cs = params.coordSys as unknown as { y: number; height: number }
      const cyTop = cs.y + (MARKER_STRIP_H - MARKER_CHIP_H) / 2
      const x = cx + m.slot * MARKER_CHIP_W
      return {
        type: 'group',
        children: [
          {
            type: 'rect',
            shape: { x, y: cyTop, width: MARKER_CHIP_W - 1, height: MARKER_CHIP_H, r: 3 },
            style: { fill: fillOf(params.dataIndex) },
          },
          {
            type: 'text',
            style: {
              text: m.glyph,
              x: x + (MARKER_CHIP_W - 1) / 2,
              y: cyTop + MARKER_CHIP_H / 2,
              textAlign: 'center',
              textVerticalAlign: 'middle',
              fill: c.glyphText,
              fontSize: 10,
              fontWeight: 'bold',
            },
          },
        ],
      } as unknown as CustomSeriesRenderItemReturn
    }
  const renderMarker = makeGlyphRenderer(markers, (i) => theme.event[markers[i].kind])
  const renderNoteMarker = makeGlyphRenderer(noteMarkers, () => theme.note)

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

  // Day Separators: a heavier vertical line at each midnight running the full
  // height of the stacked lanes — including the gaps between grids — so adjacent
  // calendar days read as one continuous divider. Drawn once (bound to grid 0 for
  // the shared x-mapping) using absolute pixel y from the lane layout; clip is off
  // for custom series so it isn't trimmed to grid 0's rect.
  const sepTop = lanes.hypno.top
  const sepBottom = lanes.events.top + lanes.events.height
  const separatorData = midnightMinutes(anchor, xMax).map((m) => ({ value: [m, m] }))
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
  const daySeparatorSeries = {
    type: 'custom' as const,
    name: 'DaySeparator',
    xAxisIndex: 0,
    yAxisIndex: 0,
    data: separatorData,
    renderItem: renderDaySeparator,
    silent: true,
    z: 4, // above the line series so the divider reads clearly
  }

  // Day/date labels: one per calendar-day span, centered under the time-axis
  // labels (below the event bars). Long form when the span is wide enough.
  const segments = daySegments(anchor, xMax)
  const dayLabelData = segments.map((s) => ({ value: [s.startMin, s.endMin] }))
  const renderDayLabel = (
    params: CustomSeriesRenderItemParams,
    api: CustomSeriesRenderItemAPI,
  ): CustomSeriesRenderItemReturn => {
    const seg = segments[params.dataIndex]
    if (!seg) return { type: 'group', children: [] } as unknown as CustomSeriesRenderItemReturn
    const x0 = api.coord([api.value(0) as number, 0])[0]
    const x1 = api.coord([api.value(1) as number, 0])[0]
    const cs = params.coordSys as unknown as { y: number; height: number }
    const long = formatDayLong(seg.date)
    // ~8px per char (bold 12px); show the long form only when it comfortably fits.
    const text = x1 - x0 > long.length * 8 + 8 ? long : formatDayShort(seg.date)
    return {
      type: 'text',
      style: {
        text,
        x: (x0 + x1) / 2,
        y: cs.y + cs.height + 34,
        textAlign: 'center',
        textVerticalAlign: 'middle',
        fill: c.axisText,
        fontSize: 12,
        fontWeight: 'bold',
      },
    } as unknown as CustomSeriesRenderItemReturn
  }

  return {
    animation: false,
    grid: [lanes.hr, lanes.hrv, lanes.events, lanes.hypno].map((g) => ({
      left: LAYOUT.left,
      right: LAYOUT.right,
      top: g.top,
      height: g.height,
      show: true, // thin border around each panel
      borderColor: c.panelBorder,
      borderWidth: 1,
    })),
    xAxis: [
      xAxisFor(c, { gridIndex: 0, min: 0, max: xMax, interval: 180 }),
      xAxisFor(c, { gridIndex: 1, min: 0, max: xMax, interval: 180 }),
      // Events lane is decoupled: no shared crosshair, its own item tooltip.
      xAxisFor(c, {
        gridIndex: 2,
        min: 0,
        max: xMax,
        interval: 180,
        label: (v: number) => formatCircadianLabel(v, anchor),
        pointer: false,
      }),
      xAxisFor(c, { gridIndex: 3, min: 0, max: xMax, interval: 180 }),
    ],
    yAxis: [
      valueYAxis(c, 0, 'HR', [hrMin, hrMax]),
      valueYAxis(c, 1, 'HRV', [hrvMin, hrvMax]),
      hiddenValueAxis(2, 'Events'),
      stageYAxis(c, 3),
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
        const lines = [formatCircadianLabel(x, anchor), `HR: ${fmt(hr, 'bpm')}`, `HRV: ${fmt(hrv, 'ms')}`]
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
      // Day Separators — one continuous full-height line per midnight.
      daySeparatorSeries,
      // Day/date row under the time axis (events grid).
      {
        type: 'custom',
        name: 'DayLabels',
        xAxisIndex: 2,
        yAxisIndex: 2,
        data: dayLabelData,
        renderItem: renderDayLabel,
        silent: true,
        z: 1,
      },
      lineSeries({ name: 'Sleep', xAxisIndex: 3, yAxisIndex: 3, data: hypnoData, color: theme.event.sleep, step: 'end' }),
      lineSeries({ name: 'HR', xAxisIndex: 0, yAxisIndex: 0, data: hrData, color: c.hrLine }),
      lineSeries({ name: 'HRV', xAxisIndex: 1, yAxisIndex: 1, data: hrvData, color: c.hrvLine }),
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
          extraCssText: DETAIL_TOOLTIP_CSS,
          formatter: (p) => {
            const e = events[(p as { dataIndex: number }).dataIndex]
            return e ? eventTooltipHtml(e.detail) : ''
          },
        },
      },
      {
        type: 'custom',
        name: 'Markers',
        xAxisIndex: 2,
        yAxisIndex: 2,
        data: glyphData(markers),
        renderItem: renderMarker,
        z: 3, // above the event bars
        tooltip: {
          trigger: 'item',
          extraCssText: DETAIL_TOOLTIP_CSS,
          formatter: (p) => {
            const m = markers[(p as { dataIndex: number }).dataIndex]
            return m ? eventTooltipHtml(m.detail) : ''
          },
        },
      },
      {
        type: 'custom',
        name: 'NoteMarkers',
        xAxisIndex: 2,
        yAxisIndex: 2,
        data: glyphData(noteMarkers),
        renderItem: renderNoteMarker,
        z: 3, // above the event bars, same strip as food/coffee glyphs
        tooltip: {
          trigger: 'item',
          extraCssText: DETAIL_TOOLTIP_CSS,
          formatter: (p) => {
            const m = noteMarkers[(p as { dataIndex: number }).dataIndex]
            return m ? eventTooltipHtml(m.detail) : ''
          },
        },
      },
    ],
  }
}
