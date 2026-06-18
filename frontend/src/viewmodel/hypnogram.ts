import type { BundleResponse } from '../api/client'
import { expandSeries, type LineData } from './series'

// Sleep stage codes -> labels (docs/bundle-contract.md: 1=deep, 2=light, 3=rem,
// 4=awake). Used for both the y-axis labels and the tooltip; the numeric code is
// also the y position (so Awake sits at the top, Deep at the bottom).
export const STAGE_LABELS: Record<number, string> = {
  1: 'Deep',
  2: 'Light',
  3: 'REM',
  4: 'Awake',
}

// Stages are 5-min epochs; break the step line across a gap of more than a few
// missing epochs so separate sleep stretches don't get bridged by a flat line.
const GAP_BREAK_MINUTES = 16

/**
 * Build the day's hypnogram as a single stepped line series over circadian
 * minutes: every sleep period's `series.stages` expanded to [t, code] points,
 * concatenated with `[t, null]` breaks between periods and across internal gaps.
 * The view-model stays theme-agnostic — color/labels are applied in the chart.
 */
export function buildHypnogram(bundle: BundleResponse): LineData {
  const dayStart = new Date(bundle.day_start)
  const out: LineData = []

  for (const sleep of bundle.sleep.all) {
    const points = expandSeries(sleep.series.stages, dayStart)
    if (points.length === 0) continue
    if (out.length > 0) {
      // Break before a new sleep period so it isn't joined to the previous one.
      out.push([out[out.length - 1][0] + 0.001, null])
    }
    for (let i = 0; i < points.length; i++) {
      if (i > 0 && points[i].t - points[i - 1].t > GAP_BREAK_MINUTES) {
        out.push([points[i - 1].t + 0.001, null])
      }
      out.push([points[i].t, points[i].value])
    }
  }
  return out
}
