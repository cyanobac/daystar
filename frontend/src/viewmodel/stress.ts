import type { BundleResponse } from '../api/client'
import { CIRCADIAN_MINUTES, toCircadianMinutes } from './circadian'

export interface StressInterval {
  start: number
  end: number
  zone: string
  color: string
}

// Light-mode pastels (from report_2026-02-22.html). Unknown zones get no band.
export const STRESS_COLORS: Record<string, string> = {
  restored: '#cdcde7', // blue
  relaxed: '#f0e8ff', // purple
  engaged: '#e8f5e8', // green
  stressed: '#fff8dc', // cornsilk
}

const DEFAULT_SPAN_MIN = 15

function median(values: number[]): number {
  if (values.length === 0) return DEFAULT_SPAN_MIN
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

/**
 * Turn the timestamped stress zone samples into full-height shading intervals.
 * Each sample covers from its time up to the next sample, but no wider than the
 * typical sample spacing — so real gaps stay unshaded rather than bridged.
 * Contiguous same-zone bands are merged into one rect for clean rendering.
 */
export function buildStressIntervals(bundle: BundleResponse): StressInterval[] {
  const dayStart = new Date(bundle.day_start)
  const samples = bundle.timeseries.stress_samples
    .filter((s) => s.timestamp != null && s.zone != null)
    .map((s) => ({ t: toCircadianMinutes(s.timestamp!, dayStart), zone: s.zone as string }))
    .sort((a, b) => a.t - b.t)

  const diffs: number[] = []
  for (let i = 1; i < samples.length; i++) diffs.push(samples[i].t - samples[i - 1].t)
  const span = median(diffs)

  const intervals: StressInterval[] = []
  for (let i = 0; i < samples.length; i++) {
    const s = samples[i]
    const color = STRESS_COLORS[s.zone]
    if (!color) continue
    const next = samples[i + 1]
    const rawEnd = next ? Math.min(next.t, s.t + span) : s.t + span
    const start = Math.max(0, s.t)
    const end = Math.min(CIRCADIAN_MINUTES, rawEnd)
    if (end <= start) continue

    const last = intervals[intervals.length - 1]
    if (last && last.zone === s.zone && Math.abs(last.end - start) < 0.001) {
      last.end = end // merge contiguous same-zone bands
    } else {
      intervals.push({ start, end, zone: s.zone, color })
    }
  }
  return intervals
}
