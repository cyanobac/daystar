# View Modes & Anchor Offsetting — Implementation Plan

## Context

The Daystar day-view currently renders exactly one **circadian day** (04:00→04:00,
1440 minutes) per screen. Two gaps motivate this work:

1. **Sleep onset is clipped.** Sleep is assigned to a circadian day by *wake time*,
   so a sleep that begins at e.g. 23:00 the previous evening has a *negative*
   circadian minute. Today it is **clamped to 0** (`viewmodel/events.ts`,
   `stress.ts`) and the pre-04:00 portion — which physically lives in the
   *previous* day's bundle — is invisible. The user can't see a night's sleep whole.
2. **No way to widen the window.** There's no 36h/48h overview to see how one day's
   sleep/activity flows into the next.

We add two complementary features:
- **View modes** `24h | 36h | 48h` — a **centered** window: the selected day's
  04:00→04:00 span sits in the middle, with the extra hours split evenly before and
  after (36h = ±6h, 48h = ±12h).
- **Anchor offset** — `◀ −3h / +3h ▶` buttons that slide the whole window earlier
  or later (±3h steps, clamped to ±12h) so the user can frame a boundary-spanning
  sleep on one chart.

**Key correction to the brainstorming docs:** they claim "TanStack Query doesn't
need to change — you're still fetching a single bundle." That's wrong. A centered
36/48h window, or any negative offset, spans **2–4 circadian days**, and each
bundle only carries its own day's data. The real work is **fetching and merging
adjacent bundles** and **parameterizing the anchor + window width** through the
view-model (today both are hardcoded: anchor = `bundle.day_start`, width = 1440 with
a `[0,1440]` clamp).

## Design overview

```
selected day (useDayNavigation) ─┐
viewMode + offsetHours (new) ─────┼─▶ windowDates() ─▶ useQueries(N bundles)
                                  │                         │
                                  └─▶ effectiveAnchor + ────┼─▶ combineBundles()
                                      windowMinutes         │        │
                                                            ▼        ▼
                                          buildDayOption(combined, window, ...) ─▶ ECharts
```

- **Anchor** moves from "always `bundle.day_start`" to an **effective anchor** =
  `selectedDay 04:00 + centeringOffset + userOffset`. The view-model already takes
  `dayStart: Date` everywhere — we just feed it a computed value instead of reading
  it off the bundle.
- **Window width** moves from hardcoded `CIRCADIAN_MINUTES` (1440) to
  `windowMinutes(viewMode)` (1440 / 2160 / 2880); the x-axis max and the
  events/stress clamp both use it.
- **Data** becomes a small set of bundles merged into one synthetic
  `BundleResponse` keyed to the effective anchor.

## Centering / offset math (the new pure core)

New module `src/state/viewWindow.ts` (pure, unit-tested):

```ts
export type ViewMode = '24h' | '36h' | '48h'

export const windowMinutes = (m: ViewMode) =>
  m === '24h' ? 1440 : m === '36h' ? 2160 : 2880

// Centered: extra width split evenly. 36h → -360, 48h → -720 (minutes).
export const centeringOffsetMin = (m: ViewMode) => -((windowMinutes(m) - 1440) / 2)

export const clampOffsetHours = (h: number) => Math.max(-12, Math.min(12, h))

/** The Date that maps to circadian-minute 0 for the current window. */
export function effectiveAnchor(dayStartIso: string, mode: ViewMode, offsetHours: number): Date {
  const base = new Date(dayStartIso).getTime()
  const shiftMin = centeringOffsetMin(mode) + offsetHours * 60
  return new Date(base + shiftMin * 60000)
}
```

`ViewWindow` is the render-facing spec threaded to the chart builders:

```ts
export interface ViewWindow { anchor: Date; minutes: number }
```

Note `dates: string[]` is deliberately **kept out** of `ViewWindow` — it's a
fetch-layer concern (it drives `useBundleWindow`), the chart builders never read
it, and folding it in would couple two unrelated lifecycles. `App` computes
`dates` and `window` separately.

`dayStartIso` is the selected day's `bundle.day_start` (its 04:00). If the selected
bundle isn't loaded yet we can also derive it as `new Date(`${date}T04:00:00`)`,
but using the bundle's value avoids any tz ambiguity — prefer that and gate
rendering on the primary bundle being present (App already does
`bundle ? <DayTimeline/> : placeholder`).

`windowDates(date, mode, offsetHours)` (also pure, tested): walk the wall-clock
window `[anchor, anchor + windowMinutes)` and collect every **circadian date** it
intersects (an instant before 04:00 belongs to the previous calendar day — mirror
`core/circadian.py`'s rule). Returns an ordered `string[]` of `YYYY-MM-DD`. Caller
intersects this with the `/days` index so missing/gap days are simply skipped.

## Data layer

`src/api/queries.ts` — add a multi-bundle hook built on TanStack's `useQueries`:

```ts
export function useBundleWindow(dates: string[]) {
  return useQueries({
    queries: dates.map((d) => ({
      queryKey: queryKeys.bundle(d),
      queryFn: () => api.getBundle(d),
    })),
  })
}
```

Reuses the existing `queryKeys.bundle` so single-day fetches stay cache-shared with
`useBundle`/prefetch (no duplicate network for the selected day). For the common
24h/offset-0 case `dates === [selectedDay]`, so behavior/caching is unchanged.

`src/viewmodel/combineBundles.ts` (new, pure, tested) —
`combineBundles(bundles: BundleResponse[], primary: BundleResponse): BundleResponse`:
- Spread `primary` as the base (keeps a valid, fully-typed `BundleResponse` and the
  primary day's `summary` for the chips), then **override** with concatenated arrays:
  `sleep.all`, `sessions`, `workouts`, `meals`, `coffee`, `notes`, `work`,
  `timeseries.daily_hr_samples`, `timeseries.stress_samples`.
- Recompute `summary.physiology.hr/hrv.{min,max}` as min-of-mins / max-of-maxes
  across the inputs (this is the only `summary` field `buildDayOption` reads for
  y-axis autoscale; `axisRange` already tolerates nulls).
- **Authoritative vs vestigial fields:** the concatenated arrays + recomputed
  `summary.physiology` are authoritative. `day_start` / `day` / `metrics` /
  `sleep.primary_id` etc. are **carried-over-but-meaningless** in a multi-day
  context — mark them `do not read` in a header comment. This is safe because the
  builder refactor **removes every `bundle.day_start` read** (builders take the
  explicit `ViewWindow.anchor` instead), so the one field that could mislead a
  consumer has no consumers. (No separate `CombinedBundle` type — not worth the
  churn of retyping every builder signature.)
- No dedup needed: each event and each HR/stress sample is bucketed to exactly one
  circadian day, so adjacent bundles don't overlap. (Trust per-day disjointness;
  note it in a comment.)
- **Memoize at the call site:** `App` wraps this in `useMemo` keyed on the loaded
  bundle references + `primary`. TanStack hands back stable refs for cached
  bundles, so the combine only recomputes when a window date newly resolves.

## View-model: parameterize anchor + window

The view-model already threads `dayStart: Date`. Change the *source* of that anchor
and the clamp width. Representative edits (each module has a `*.test.ts` to update):

- `viewmodel/events.ts` — `buildTimelineEvents(bundle, anchor, windowMin)`;
  `makeEvent` clamps `start`/`end` to `[0, windowMin]` instead of `[0, 1440]` and
  **drops events fully outside** the window.
- `viewmodel/stress.ts` — `buildStressIntervals(bundle, anchor, windowMin)`; clamp
  intervals to `[0, windowMin]`, drop out-of-window bands.
- `viewmodel/series.ts` — `buildMergedHr(bundle, anchor)` /
  `buildMergedHrv(bundle, anchor)`; pass `anchor` to `expandSeries`/`seriesToTrack`
  instead of `new Date(bundle.day_start)`. **No clamp needed** — ECharts clips line
  points to the x-axis range automatically.
- `viewmodel/hypnogram.ts` — `buildHypnogram(bundle, anchor)`; same, no clamp.
- `viewmodel/circadian.ts` — **unchanged.** `toCircadianMinutes` already takes an
  arbitrary anchor; `formatCircadianLabel` already wraps `mod 1440`, so wall-clock
  labels are correct for minutes up to 2880+. Verified, no edit.

## Chart layer

- `chart/buildDayOption.ts` — signature `buildDayOption(bundle, theme, events,
  window)` where `window: ViewWindow` (a render-facing object — see below). Replace
  the four hardcoded `max: CIRCADIAN_MINUTES` with `max: window.minutes`; pass
  `window.anchor` down to the series/stress/hypno builders. Keep `interval: 180`
  (3h ticks → 16 labels at 48h, acceptable). Vertical `LAYOUT` is unchanged — view
  modes only stretch the x density.
- `chart/buildZoomOption.ts` — accept the combined `bundle` + `window.anchor` and
  convert `event.startTs/endTs` with that anchor (zoom autoscales to the event, so
  centering/offset are irrelevant inside zoom — it just needs a consistent anchor;
  the event's series points are present because `combineBundles` concatenated them).
- `chart/chartShared.ts` — no change (`xAxisFor` already takes `min`/`max` params;
  `axisRange`/`nearestValue`/`windowMinMax` are width-agnostic).
- `chart/DayTimeline.tsx` — add a `window` prop, thread it into the builders and
  into `buildTimelineEvents`.

## State + UI

State stays split (less churn than the brainstorm's single `useReducer`, keeps the
nice prev/next-over-index logic in `useDayNavigation`):

- **Date** — `useDayNavigation` (unchanged).
- **Zoom** — `selected` in `App.tsx` (unchanged).
- **viewMode + offsetHours** — new. `viewMode` persists to
  `localStorage['daystar-viewmode']` (mirror the theme pattern in
  `theme/ThemeProvider.tsx`); `offsetHours` is plain state **reset to 0 when
  `nav.day` changes** (extend the existing `prevDay`-during-render reset that
  already clears `selected`). A tiny pure reducer + actions
  (`setViewMode`/`offset`) can live in `state/viewWindow.ts` for testability, but
  `useState` is sufficient.

`App.tsx` wiring:
1. Compute `dates = windowDates(nav.day, viewMode, offsetHours)` ∩ days-index.
2. `const results = useBundleWindow(dates)`; `primary = results.find(day === nav.day)`.
3. `combined = useMemo(() => combineBundles(loadedBundles, primary), [loadedBundles, primary])`;
   `window: ViewWindow = { anchor: effectiveAnchor(primary.day_start, viewMode, offsetHours), minutes: windowMinutes(viewMode) }`.
4. `SummaryChips` keeps showing `primary.summary` (selected day only).
5. Pass `combined` + `window` to `DayTimeline`.
6. Prefetch: extend the existing neighbor prefetch to also warm the window dates.

`components/DayHeader.tsx` — add, next to the theme toggle (hidden while zoomed,
since the whole header already hides):
- A **segmented control** `24h | 36h | 48h` → `onSetViewMode`.
- **Offset controls** `◀ −3h | {offset≠0 ? "+Nh ⟲" : ""} | +3h ▶`; clicking applies
  `clampOffsetHours`. Show the current offset and a reset-to-0 affordance when
  non-zero. Add matching `data-theme` CSS tokens in `index.css`/`App.css`
  (buttons reuse existing header-button styles).
- *(Optional)* `Shift+←/→` keyboard offset in `useKeyboardNav` — include only if
  cheap; not required.

## Files

New:
- `src/state/viewWindow.ts` (+ `.test.ts`) — `ViewMode`, `ViewWindow`,
  `windowMinutes`, `centeringOffsetMin`, `clampOffsetHours`, `effectiveAnchor`,
  `windowDates`.
- `src/viewmodel/combineBundles.ts` (+ `.test.ts`).

Modified:
- `src/api/queries.ts` — `useBundleWindow`.
- `src/viewmodel/{events,stress,series,hypnogram}.ts` (+ their `.test.ts`) — anchor
  + window params.
- `src/chart/{buildDayOption,buildZoomOption,DayTimeline.tsx}` — window threading.
- `src/App.tsx` — window state, multi-bundle fetch, combine, prop wiring.
- `src/components/DayHeader.tsx` (+ CSS) — view-mode selector + offset controls.
- `docs/frontend.md` — document view modes + offset (update "Interactions" and add
  the multi-bundle/anchor notes); add a follow-up note if anything is deferred.

## Verification

1. **Unit tests** (`npm run test` from `frontend/`): new tests for `viewWindow`
   (centering math: 36h→−360, 48h→−720; `windowDates` returns 1 day for
   24h/offset-0, 3 for 48h/offset-0, more with offset; clamp at ±12) and
   `combineBundles` (concatenation + physiology min/max). Update the
   events/stress/series/hypnogram tests for the new anchor/window signatures
   (assert the previously-clipped pre-04:00 sleep now renders at a negative→visible
   minute when the anchor is shifted earlier).
2. **Build + lint**: `npm run build` (tsc) and `npm run lint` clean.
3. **Manual** (`npm run dev`, backend up): on a day with a boundary-spanning sleep,
   confirm 24h shows it clipped, then **offset −3h a couple times** reveals the full
   sleep onset (previous day's bundle fetched, no console 404 spam on gap days).
   Toggle **36h/48h** and confirm the selected day is centered with the neighbor
   day(s) flanking it, stress/HR/HRV/hypnogram/events all stretch correctly, the
   x-axis labels read true wall-clock across the boundary, and the crosshair
   tooltip is accurate. Confirm **viewMode persists** across reload but **offset
   resets** when navigating to another day. Confirm **click-to-zoom** still works in
   each mode and **Esc/Back** returns to the (still-wide) day view.
