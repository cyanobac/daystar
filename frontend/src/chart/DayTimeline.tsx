import { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import type { BundleResponse } from '../api/client'
import { buildDayOption, CHART_HEIGHT } from './buildDayOption'

/** The day timeline chart. All complexity lives in buildDayOption + viewmodel. */
export function DayTimeline({ bundle }: { bundle: BundleResponse }) {
  const option = useMemo(() => buildDayOption(bundle), [bundle])
  return (
    <div
      style={{
        marginTop: 20,
        padding: '8px 12px',
        border: '1px solid #888',
        borderRadius: 6,
        boxSizing: 'border-box',
      }}
    >
      <ReactECharts option={option} notMerge style={{ height: CHART_HEIGHT, width: '100%' }} />
    </div>
  )
}
