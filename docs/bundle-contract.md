# Daystar bundle contract (v1)

The **bundle** is the semantic, per-circadian-day payload the bundler builds from
the imported DB state (`daystar/bundler/`), written to
`backend/bundles/bundle_YYYY-MM-DD.json`. It is the contract layer meant to feed
the future API / React frontend. Keep it **semantic and timestamp-based** — no
pre-rendered chart/bin shapes. The builder (`builder.py:build_bundle`) is the
source of truth; this document describes the conventions a consumer relies on.

This contract is now also enforced in code by `daystar.api.schemas.BundleResponse`
and exposed through FastAPI's OpenAPI document. Treat this markdown as the
human-readable contract reference and the Pydantic model as the machine-checked
one.

Timestamps are **naive local** ISO-8601 strings (no offset); see
`docs/adr/0001-circadian-day.md` and `LOCAL_TZ`.

## Top-level shape

```jsonc
{
  "bundle_version": "v1",
  "generated_at": "...",                 // when this bundle was built
  "day": "2026-02-26",                   // the circadian day
  "day_start": "2026-02-26T04:00:00",    // 04:00 anchor
  "day_end":   "2026-02-27T04:00:00",    // +24h
  "sources":  { "oura": true, "apple": true, "stress": false },
  "sleep":    { "all": [...], "primary_id": ..., "nap_ids": [...], "carryover_ids": [...] },
  "sessions": [ <event> ],               // Oura meditation/rest
  "workouts": [ <event> ],               // Apple workouts
  "meals":    [ <food event> ],
  "coffee":   [ <food event> ],
  "notes":    [ ... ],
  "work":     [ ... ],
  "metrics":  { "oura": {...}|null, "apple": {...}|null, "derived": {...}|null },
  "timeseries": { "daily_hr_samples": [...], "stress_samples": [...] },
  "summary":  { ... }                    // derived rollups (see below)
}
```

`sources` flags are presence booleans: `oura` (sleeps/sessions/oura_metrics),
`apple` (workouts/apple_metrics/daily_hr_samples), `stress` (stress_samples).

## The series convention (read this before charting HR/HRV)

Every time-series inside an event — `series.hr`, `series.hrv`, `series.motion`,
`series.stages` — has the **same shape**:

```jsonc
{
  "start": "2026-02-26T06:28:29",  // absolute timestamp of items[0]
  "interval_seconds": 300.0,        // spacing between items
  "items": [null, null, 64.0, ...], // values; null = gap / no reading
  "source": "oura_sleep"            // provenance + resolution tier
}
```

- **Absolute time of point `i` = `start + i * interval_seconds`.** That's the only
  math needed to place any series on a shared time axis.
- `items` may contain `null` for gaps — skip them; do not interpolate in the
  contract.
- The series is `null` when the event has no data for that channel.

Item meaning by channel:

| channel  | values                       | notes |
|----------|------------------------------|-------|
| `hr`     | bpm (float)                  | |
| `hrv`    | ms (float)                   | Oura only (sleep/sessions) |
| `motion` | 1–4 intensity (int)          | sleep only, 30s epochs |
| `stages` | sleep stage code (int)       | sleep only; **1=deep, 2=light, 3=rem, 4=awake** (verify against `docs/api-notes/oura.md` before labeling in UI) |

`source` values and their resolution tier (used for HR precedence, below):

| source         | channel(s)            | typical interval |
|----------------|-----------------------|------------------|
| `oura_session` | hr, hrv, motion       | 5 s              |
| `apple_workout`| hr                    | ~variable (≈seconds) |
| `oura_sleep`   | hr, hrv, motion, stages | 300 s (5 min)  |
| `apple_daily`  | bpm (background)      | ~irregular, ~3 min |

`timeseries.daily_hr_samples` is the **Apple background HR** as absolute points
(`{ "timestamp", "bpm", "source": "apple_daily" }`) rather than an interval
series — it covers the whole day, including the gaps between events.

## HR / HRV rendering (Option C — merge in the renderer)

The bundle deliberately **does not** ship a pre-merged full-day HR lane. It ships
the raw materials, non-redundantly, and the renderer composes:

- **Per-event view** ("select an event, see its HR/HRV"): render
  `event.series.hr` / `event.series.hrv` directly. HRV exists only on Oura
  sleeps/sessions.
- **Full-day HR panel**: lay the **`apple_daily` background** down as the base
  line, then overlay each event's `series.hr` within its `[start, end]` window.
  Where windows overlap, prefer the higher-resolution source — precedence
  `oura_session > apple_workout > oura_sleep > apple_daily` (equivalently: smaller
  `interval_seconds` wins). You can either composite one merged array or just draw
  layered series.
- **Y-axis scaling** for both panels comes from `summary.physiology.hr.min/max`
  and `summary.physiology.hrv.min/max` — the day's range across all sources.
- **Downsampling** (e.g. LTTB to the chart's pixel width) is the renderer's job;
  the bundle ships full resolution.

Rationale and the rejected alternatives are recorded in `docs/HANDOFF.md`
(Phase 7). A backend-side merged `timeseries.hr` lane remains deferred and would
only be worth adding if a second client needs the identical merged series.

## Sleep classification

`sleep.all` is the canonical, chronologically-sorted list of sleep DTOs.
`primary_id` / `nap_ids` / `carryover_ids` **index into `all` by `id`** (no
duplication): `primary` = the longest period that woke within the day,
`carryover` = a period still in progress at `day_end`. Resolve with
`new Map(all.map(s => [s.id, s]))`.

A sleep DTO carries `id`, `start`, `end`, `session_type`, `durations`
(`*_seconds`), `metrics` (`efficiency`, `avg_hr`, `avg_hrv`, `lowest_hr`, …), and
`series` (`hr`, `hrv`, `motion`, `stages`).

## Events: sessions, workouts, food, notes, work

Each is a normalized DTO with `id`, `start`, `end`, a typed payload, and (for
sessions/workouts) a `series` block. `meals` vs `coffee` are split out of the
food events by the builder. See `normalize.py` for exact fields.

## metrics

`metrics.oura`, `metrics.apple`, `metrics.derived` are per-day metric rows with
bookkeeping columns (`day`, `*_at`) stripped, or `null` when absent. `derived` is
the cross-source second-pass (z/mean7/std7), not yet populated.

## summary (derived rollups)

```jsonc
"summary": {
  "sources": {...},
  "sleep": { "has_primary", "primary_minutes", "primary_window",
             "primary_stage_minutes": {deep,rem,light,awake},
             "primary_efficiency", "primary_avg_hr", "primary_avg_hrv",
             "primary_lowest_hr", "nap_count", "nap_minutes", "carryover_count" },
  "sessions": { "count", "total_minutes" },
  "workouts": { "count", "total_minutes", "total_distance_mi" },
  "meals":  { "count" }, "coffee": { "count" }, "notes": { "count" },
  "work":   { "count", "total_minutes" },
  "physiology": {
    "daily_hr_sample_count": 486,
    "hr":  { "min", "max", "avg", "observation_count", "sources": [...] },
    "hrv": { "min", "max", "avg", "observation_count", "sources": [...] },
    "hrv_sdnn_daily": null            // Apple's daily SDNN scalar, if present
  },
  "stress": { "sample_count", "coverage_minutes",
              "zone_minutes": {stressed,engaged,relaxed,restored},
              "dominant_zone", "transition_count" }
}
```

`physiology.hr.min/max` span **all** HR sources; `hr.avg` uses **only** the
`apple_daily` background (evenly-spaced → unbiased day baseline) and is `null`
when Apple background is absent. `physiology.hrv` is over the Oura sleep/session
HRV arrays; Apple's lone daily SDNN is surfaced separately as `hrv_sdnn_daily`.

## timeseries

- `daily_hr_samples`: `[ { "timestamp", "bpm", "source": "apple_daily" } ]`,
  ordered by time — the Apple background HR lane.
- `stress_samples`: `[ { "timestamp", "zone", "source": "oura_screenshot" } ]`,
  ordered by time — 15-minute OCR'd Oura stress zones
  (`stressed|engaged|relaxed|restored`). Binning is a renderer concern; the
  per-day rollup is in `summary.stress`.
