import type { BundleResponse } from '../api/client'
import type { components } from '../api/types.gen'
import { toCircadianMinutes } from './circadian'

type Series = components['schemas']['Series']

export interface HrPoint {
  /** circadian minutes */
  t: number
  value: number
}

/** A line-series data array: [t, value] points with [t, null] gap breaks. */
export type LineData = [number, number | null][]

// Resolution precedence for the full-day merge (higher wins on overlap), per
// docs/bundle-contract.md: oura_session > apple_workout > oura_sleep >
// apple_daily. Equivalent to "smaller interval_seconds wins". Shared by the HR
// and HRV lanes (HRV only ever sees the oura_* sources).
const SOURCE_PRIORITY: Record<string, number> = {
  oura_session: 3,
  apple_workout: 2,
  oura_sleep: 1,
  apple_daily: 0,
}

interface SourceTrack {
  priority: number
  /** coverage window in circadian minutes */
  start: number
  end: number
  points: HrPoint[]
}

// Break the merged line wherever consecutive points are more than this far apart
// (no-data region), so we don't draw a long straight connector across gaps.
const GAP_BREAK_MINUTES = 12

/**
 * Expand a contract interval-series into circadian-minute points, skipping the
 * `null` gap items (no interpolation, per the contract).
 */
export function expandSeries(series: Series | null, dayStart: Date): HrPoint[] {
  if (!series || series.start == null || series.interval_seconds == null) return []
  const t0 = toCircadianMinutes(series.start, dayStart)
  const stepMin = series.interval_seconds / 60
  const points: HrPoint[] = []
  series.items.forEach((v, i) => {
    if (v == null) return
    points.push({ t: t0 + i * stepMin, value: v as number })
  })
  return points
}

function seriesToTrack(series: Series | null, dayStart: Date): SourceTrack | null {
  const points = expandSeries(series, dayStart)
  if (points.length === 0 || !series) return null
  return {
    priority: SOURCE_PRIORITY[series.source ?? ''] ?? 0,
    start: points[0].t,
    end: points[points.length - 1].t,
    points,
  }
}

/**
 * Merge a set of source tracks into one line, keeping each track's points unless
 * a higher-priority track's window covers them. Returns a sorted line-series
 * data array with gap breaks.
 */
function mergeTracks(tracks: SourceTrack[]): LineData {
  const merged: HrPoint[] = []
  for (const track of tracks) {
    const higher = tracks.filter((o) => o.priority > track.priority)
    for (const p of track.points) {
      if (higher.some((h) => p.t >= h.start && p.t <= h.end)) continue
      merged.push(p)
    }
  }
  merged.sort((a, b) => a.t - b.t)
  return withGapBreaks(merged)
}

/** Insert [t, null] breaks between points separated by more than the gap limit. */
function withGapBreaks(points: HrPoint[]): LineData {
  const out: LineData = []
  for (let i = 0; i < points.length; i++) {
    if (i > 0 && points[i].t - points[i - 1].t > GAP_BREAK_MINUTES) {
      out.push([points[i - 1].t + 0.001, null])
    }
    out.push([points[i].t, points[i].value])
  }
  return out
}

/**
 * Compose the full-day HR lane from the Apple background plus each event's HR
 * series, keeping the highest-resolution source wherever windows overlap (a
 * lower-priority point is dropped if any higher-priority track covers its time).
 * Returns a single line-series data array with gap breaks.
 */
export function buildMergedHr(bundle: BundleResponse): LineData {
  const dayStart = new Date(bundle.day_start)
  const tracks: SourceTrack[] = []

  const eventSeries: (Series | null)[] = [
    ...bundle.sleep.all.map((s) => s.series.hr),
    ...bundle.sessions.map((s) => s.series.hr),
    ...bundle.workouts.map((w) => w.series.hr),
  ]
  for (const s of eventSeries) {
    const track = seriesToTrack(s, dayStart)
    if (track) tracks.push(track)
  }

  // Apple background HR (absolute points, lowest priority).
  const bgPoints: HrPoint[] = bundle.timeseries.daily_hr_samples
    .filter((p) => p.timestamp != null && p.bpm != null)
    .map((p) => ({ t: toCircadianMinutes(p.timestamp!, dayStart), value: p.bpm as number }))
  if (bgPoints.length > 0) {
    tracks.push({
      priority: SOURCE_PRIORITY.apple_daily,
      start: bgPoints[0].t,
      end: bgPoints[bgPoints.length - 1].t,
      points: bgPoints,
    })
  }

  return mergeTracks(tracks)
}

/**
 * Compose the full-day HRV lane. HRV exists only on Oura sleeps/sessions (no
 * Apple background), merged with the same precedence as HR.
 */
export function buildMergedHrv(bundle: BundleResponse): LineData {
  const dayStart = new Date(bundle.day_start)
  const tracks: SourceTrack[] = []
  const hrvSeries: (Series | null)[] = [
    ...bundle.sleep.all.map((s) => s.series.hrv),
    ...bundle.sessions.map((s) => s.series.hrv),
  ]
  for (const s of hrvSeries) {
    const track = seriesToTrack(s, dayStart)
    if (track) tracks.push(track)
  }
  return mergeTracks(tracks)
}
