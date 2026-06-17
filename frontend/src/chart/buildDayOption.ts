import type { EChartsOption } from 'echarts'
import type { BundleResponse } from '../api/client'
import { buildMergedHr } from '../viewmodel/series'
import { CIRCADIAN_MINUTES, formatCircadianLabel } from '../viewmodel/circadian'

const HR_COLOR = '#c0392b'

/** Pad a [min,max] HR range a little; fall back to a sane default if absent. */
function hrAxisRange(min: number | null, max: number | null): [number, number] {
  if (min == null || max == null) return [40, 120]
  const pad = Math.max(2, Math.round((max - min) * 0.08))
  return [Math.floor(min - pad), Math.ceil(max + pad)]
}

/**
 * Build the ECharts option for the day view. M2: a single HR lane on the shared
 * circadian X-axis. HRV / Events / stress lanes are added in later milestones.
 */
export function buildDayOption(bundle: BundleResponse): EChartsOption {
  const hrData = buildMergedHr(bundle)
  const hr = bundle.summary.physiology.hr
  const [yMin, yMax] = hrAxisRange(hr.min, hr.max)

  return {
    animation: false,
    grid: { left: 56, right: 24, top: 28, bottom: 36 },
    xAxis: {
      type: 'value',
      min: 0,
      max: CIRCADIAN_MINUTES,
      interval: 180, // 3-hour rulers
      axisLabel: { formatter: (v: number) => formatCircadianLabel(v) },
      axisTick: { show: false },
      splitLine: { show: true, lineStyle: { color: '#eee' } },
    },
    yAxis: {
      type: 'value',
      name: 'HR',
      nameLocation: 'end',
      nameTextStyle: { align: 'right' },
      min: yMin,
      max: yMax,
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line' },
      valueFormatter: (v) => (v == null ? '—' : `${Math.round(v as number)} bpm`),
    },
    series: [
      {
        type: 'line',
        name: 'HR',
        data: hrData,
        showSymbol: false,
        connectNulls: false,
        sampling: 'lttb',
        lineStyle: { width: 1.5, color: HR_COLOR },
        emphasis: { disabled: true },
      },
    ],
  }
}
