import type { BundleResponse } from '../api/client'

// Merge several adjacent circadian-day bundles into one synthetic bundle so a
// multi-day window (36h/48h, or a 24h window offset across the 04:00 boundary) can
// be rendered by the existing chart builders. Each event and each HR/stress sample
// is bucketed to exactly one circadian day, so adjacent bundles never overlap and
// no dedup is needed — we just concatenate.
//
// AUTHORITATIVE vs VESTIGIAL: only the concatenated arrays and the recomputed
// `summary.physiology` (HR/HRV min/max, used for y-axis autoscale) are meaningful
// on the combined object. `day_start` / `day` / `metrics` / `sleep.primary_id` etc.
// are carried over from `primary` and are NOT meaningful across days — DO NOT READ
// them off a combined bundle. (This is safe because the chart builders take an
// explicit anchor and never read `bundle.day_start`.)

type Scalar = number | null

/** min over the non-null values, or null if all null. */
function minOf(values: Scalar[]): Scalar {
  const nums = values.filter((v): v is number => v != null)
  return nums.length ? Math.min(...nums) : null
}

/** max over the non-null values, or null if all null. */
function maxOf(values: Scalar[]): Scalar {
  const nums = values.filter((v): v is number => v != null)
  return nums.length ? Math.max(...nums) : null
}

/**
 * Combine `bundles` (which must include `primary`) into one BundleResponse keyed
 * for multi-day rendering. The single-bundle case returns an equivalent object.
 */
export function combineBundles(
  bundles: BundleResponse[],
  primary: BundleResponse,
): BundleResponse {
  if (bundles.length <= 1) return primary

  const phys = primary.summary.physiology
  return {
    ...primary,
    sleep: {
      ...primary.sleep,
      all: bundles.flatMap((b) => b.sleep.all),
    },
    sessions: bundles.flatMap((b) => b.sessions),
    workouts: bundles.flatMap((b) => b.workouts),
    meals: bundles.flatMap((b) => b.meals),
    coffee: bundles.flatMap((b) => b.coffee),
    notes: bundles.flatMap((b) => b.notes),
    work: bundles.flatMap((b) => b.work),
    timeseries: {
      daily_hr_samples: bundles.flatMap((b) => b.timeseries.daily_hr_samples),
      stress_samples: bundles.flatMap((b) => b.timeseries.stress_samples),
    },
    summary: {
      ...primary.summary,
      physiology: {
        ...phys,
        hr: {
          ...phys.hr,
          min: minOf(bundles.map((b) => b.summary.physiology.hr.min)),
          max: maxOf(bundles.map((b) => b.summary.physiology.hr.max)),
        },
        hrv: {
          ...phys.hrv,
          min: minOf(bundles.map((b) => b.summary.physiology.hrv.min)),
          max: maxOf(bundles.map((b) => b.summary.physiology.hrv.max)),
        },
      },
    },
  }
}
