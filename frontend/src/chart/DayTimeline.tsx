import { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import type { BundleResponse } from '../api/client'
import { buildDayOption, CHART_HEIGHT } from './buildDayOption'

/** The day timeline chart. All complexity lives in buildDayOption + viewmodel. */
export function DayTimeline({ bundle }: { bundle: BundleResponse }) {
  const option = useMemo(() => buildDayOption(bundle), [bundle])
  return (
    <ReactECharts
      option={option}
      notMerge
      style={{ height: CHART_HEIGHT, width: '100%', marginTop: 20 }}
    />
  )
}
