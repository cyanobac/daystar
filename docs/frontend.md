# Daystar Frontend (the day-view UI)

The single-user web **day view** under `frontend/`. It reads the bundle API and
renders a circadian day as a stacked multi-lane timeline, with a dark/light
theme, per-event hover detail, and click-to-zoom into a single event. The window
can be **widened** (24h / 36h / 48h, centered on the selected day) and **slid**
earlier/later by an hour offset, to frame a sleep that spans the 04:00 boundary.

Stack: **React + Vite + TypeScript**, **Apache ECharts** (tree-shaken
`echarts/core` build registered in `chart/echarts.ts`, rendered via
`echarts-for-react/lib/core`), **TanStack Query** for data, **Vitest** for unit
tests. Light/personal scale, localhost-first.

This is the current-state reference. The original design plan lives in
`docs/plans/frontend/phase1_spec.md`; what shipped is recorded session-by-session
in `docs/archive/`.

## Contract & data flow

The frontend stays locked to the bundle contract (`docs/bundle-contract.md`) via
TS types **codegen'd from `/openapi.json`** with `openapi-typescript`
(`npm run gen:types` → `src/api/types.gen.ts`, committed). It talks to the API
through Vite's dev proxy (`/api/*` → `127.0.0.1:8000`; override with
`VITE_API_TARGET`).

```
/days ─▶ useDays ─▶ source-presence lookup (is the selected day fully populated?)
calendar nav (←/→ ±1 day, default today, clamped) + header date picker ─▶ selected day
  └▶ if any source missing: POST /days/{date}/ensure ─▶ poll GET /days/{date}/ensure
       └▶ on done: invalidate ['days'] + ['bundle'] (data flows in)
/days/{date}/bundle ─▶ useBundleWindow(dates) ─▶ combineBundles ─▶ view-model ─▶ ECharts
```

A 24h/offset-0 window is one bundle; a wider or offset window spans **2–4
circadian days**, fetched in parallel by `useBundleWindow` (TanStack `useQueries`,
cache-shared with `useBundle`/prefetch) and merged into one synthetic
`BundleResponse` by `viewmodel/combineBundles.ts`. The set of dates a window
touches is computed by `state/viewWindow.ts:windowDates`. **Navigation is no
longer gated to days that have data** — the bundle endpoint builds on demand and
returns an *empty* bundle (never 404) for a data-less day, so every window date is
fetched and a missing day simply renders empty until its on-demand fetch lands
(see [On-demand fetch](#on-demand-fetch--free-form-navigation)).

`src/api/`: `client.ts` (fetch + contract type re-exports, incl. `ensureDay` /
`getEnsureStatus`), `queries.ts` (`useDays`, `useBundle`, `useBundleWindow`,
`usePrefetchBundles`, plus `useEnsureDay` / `useEnsureStatus`), `types.gen.ts`
(generated).

## Layers

The codebase separates a **pure, unit-tested view-model** from the **chart/React**
assembly. ECharts never sees timestamps — only circadian minutes.

### `src/viewmodel/` — pure bundle → chart transforms (the tested core)

Each module has a `*.test.ts` beside it.

- `circadian.ts` — `toCircadianMinutes(ts, anchor)` (a plain diff from the anchor)
  and `formatCircadianLabel(min, anchor)` (→ wall-clock "HH:MM", handles values
  outside [0,1440], so it stays correct across a 36/48h window). Minute 0 = the
  anchor, and the label's origin is the **anchor's wall-clock time** (not a fixed
  04:00) — so ticks/tooltips track the window: 24h-aligned reads 04:00 at the left,
  48h-aligned 16:00 (the day's 04:00 sits centered), and each offset step shifts
  them accordingly.
  The **anchor is no longer always the bundle's 04:00**: the builders take an
  explicit `anchor: Date` (the *effective anchor*) and the window width, so the
  same code renders a 24h, 36h, or offset window.
- `series.ts` — `expandSeries` (contract interval-series → `{t, value}` points,
  skipping nulls) and `buildMergedHr`/`buildMergedHrv` (the "Option C"
  highest-resolution-wins merge across event series + Apple background, with gap
  breaks). Take the explicit `anchor`; lines aren't clamped (ECharts clips to the
  axis range).
- `hypnogram.ts` — `buildHypnogram` (each sleep's `series.stages` → stepped
  `[circadian-minute, code]` line, broken between sleep periods) and
  `STAGE_LABELS` (1=Deep, 2=Light, 3=REM, 4=Awake). Takes the explicit `anchor`.
- `events.ts` — `buildTimelineEvents(bundle, anchor, windowMin)` →
  precedence-ordered `TimelineEvent` **bars** (work < sleep < meditation < run <
  walk — **Work draws first/underneath** since it often brackets naps/meditation/
  food), each carrying circadian `start`/`end` **clamped to `[0, windowMin]`** for
  drawing (events fully outside the window are dropped), raw `startTs`/`endTs` for
  the zoom window, and a `detail`. Work bars also carry the raw `source`
  `WorkSessionDTO` for click-to-edit. An **open work session** (null `end`) runs to
  the window's right edge with an "…" clock. Also `buildFoodMarkers(bundle, anchor,
  windowMin)` → `FoodMarker`s and `buildNoteMarkers(bundle, anchor, windowMin)` →
  `NoteMarker`s: **one item per glyph** (each independently clickable) — meals (`F`)
  + coffee (`C`), and notes (`N`, at the note's timestamp), greedily **grouped when
  within 15 min** of others of their own kind (via the shared `groupWithin` helper).
  A group's items share an `atMin` anchor, `slots`, and combined `detail`, laid out
  side-by-side via `slot`. `isZoomableKind(kind)` gates click-to-zoom to
  sleep/meditation/run/walk (work/food/coffee/note don't zoom — they open their
  entry screen, see below).
- `eventDetails.ts` — `sleepDetail`/`sessionDetail`/`workoutDetail`/`workDetail`
  (open session → "…") → a `{title, rows}` listing only present fields, **durations
  as HH:MM** (plus distance/pace for workouts). `foodGroupDetail(members)` builds a
  food group's combined popover (one row per item incl. its `food.score`, titled
  Food / Coffee / Food & Coffee). `noteGroupDetail(notes)` builds a note group's
  combined popover (one row per note: clock + "Type — text", titled Note / Notes).
- `stress.ts` — `buildStressIntervals(bundle, anchor, windowMin)` → contiguous
  same-zone bands clamped to the window; `KNOWN_STRESS_ZONES`.
- `combineBundles.ts` — `combineBundles(bundles, primary)` merges adjacent days'
  bundles into one synthetic `BundleResponse` (concatenated event/timeseries
  arrays + recomputed `summary.physiology` min/max). `day_start`/`day`/`metrics`
  are carried from `primary` for the chips but are **vestigial — never read off a
  combined bundle**; the builders take the explicit anchor instead.
- `format.ts` — display helpers (`formatHoursMinutes`, `titleCase`, `formatDayTitle`).

The view-model is **theme-agnostic**: it returns semantic ids (`kind`, `zone`,
stage code) and color is applied in the chart/components from the active theme.

### `src/chart/` — ECharts assembly

- `echarts.ts` — the tree-shaken ECharts registration point: `echarts/core` +
  line/custom charts, grid/tooltip/axisPointer components, canvas renderer. Adding
  a chart feature means registering its module here. `DayTimeline` passes this
  instance to `echarts-for-react/lib/core`.
- `buildDayOption.ts` — `buildDayOption(bundle, theme, events, markers, noteMarkers,
  window, height)` → one ECharts `option` with **four stacked grids** on a shared
  circadian X-axis: hypnogram, HR, HRV (line lanes), and an events lane. The events
  lane has a **thin top marker strip** (food/coffee `F`/`C` + note `N` glyph chips,
  each with its **left edge at its start time** and staggered to the right per group)
  above the overlapping precedence-ordered "fat bars" (drawn by the `Events` +
  `Markers` + `NoteMarkers` custom series). Detail tooltips are constrained
  to ~40ch (`extraCssText`) so long work/food text wraps taller, not wider. The
  X-axis max is `window.minutes` (1440 / 2160 / 2880) and `window.anchor` is
  threaded to the builders. Linked crosshair + unified tooltip over the data lanes;
  full-height stress shading behind them. The X-axis ticks are **12-hour clock
  labels** (`4 am` / `1 pm`; the tooltip keeps off-the-hour minutes, `4:30 pm`).
  **Day Separator** lines (a heavier vertical rule than the 3h grid, `chart.daySeparator`)
  run continuously at each **midnight** through all lanes and the gaps between them,
  and a **day/date row** sits
  under the time labels naming each calendar day in the window (`Fri 2026-05-29`,
  or just `Fri` when the span is too narrow) — both derived from
  `viewmodel/circadian.ts:midnightMinutes` / `daySegments`. The lane
  `LAYOUT` is tuned for the `CHART_HEIGHT` baseline and **scaled** to the measured
  `height` so the chart fills the viewport while keeping its proportions; the
  whitespace (top/bottom margins + the three inter-grid gaps) scales too but is
  **clamped to a minimum**, so the lane heights (not the gaps) absorb a shrinking
  viewport and the bold lane name labels never collide with the lane above. Those
  names (`HR`/`HRV`/`Sleep`/`Events`, via `chartShared.ts:axisNameStyle`) are a
  point bigger than the tick labels and bold.
- `buildZoomOption.ts` — the zoom `option`: the selected event's time window
  across only its relevant lanes, y-axes autoscaled to the event. Reuses the
  day-wide series builders (passed the window `anchor`) and just windows the
  X-axis; the active view mode/offset don't affect zoom. Day Separator lines are
  drawn for any midnight inside the zoomed window (e.g. a sleep crossing midnight).
- `zoomLayout.ts` (unit-tested) — pure `lanesForKind(kind)` and
  `computeLaneGrids(n, totalHeight)` (stack N lanes filling the height).
- `chartShared.ts` — helpers shared by both builders so they can't drift:
  `axisRange`, `nearestValue`, `windowMinMax`, and themed `xAxisFor` /
  `valueYAxis` / `stageYAxis` / `lineSeries` factories.
- `DayTimeline.tsx` — owns the ECharts instance; renders the day option or, when
  an event is selected (prop from `App`), the zoom option + a `← Back` bar.

### `src/state/`, `src/components/`, `src/hooks/`, `src/theme/`

- `state/viewWindow.ts` (unit-tested) — the pure core for view modes + offset:
  `windowMinutes`, `centeringOffsetMin` (the centered window splits the extra
  width evenly around the day), `clampOffsetHours` (±12h), `effectiveAnchor`
  (selected-day 04:00 + centering + offset → the Date that maps to circadian-minute
  0), and `windowDates` (the circadian dates a window spans). Exports the
  `ViewWindow { anchor, minutes }` type threaded to the chart.
- `components/` — `DayHeader` (a **single control row**, every control the same
  40px height; left cluster: the date title (`Sat 2026-02-28`) — a **button that
  opens a native `<input type="date">`** (`max=today`) — then **←**, **◀ −3h**,
  **+3h ▶**, **→**, then a **compact offset reset** (`↺ +3h`, shown only when offset
  ≠ 0; click re-aligns) kept **to the right of →** so the −3h/+3h/Next buttons never
  shift; right cluster (pushed right): a **View Mode** dropdown (`MenuButton`,
  **labelled with the active mode** — 24h/36h/48h, current checked), a **Custom** dropdown (+ Foods /
  + Work / + Note, opening the entry screens), a **Refresh** (`⟳`) button, and the
  theme toggle), `MenuButton` (a reusable click-to-open popup menu — toggle, then
  click-away/Esc close — with a static label), `SummaryChips` (at-a-glance
  counts/totals — always the **selected day only**; chips for Sleep / Meditation /
  Workouts / **Work** / **Food** / **Coffee** / Stress / **Notes** double as the
  events-lane legend. The **Notes** chip shows a **hover popover** with the day's
  note text(s), and the chip / each popover row is **clickable to edit** that note
  (`onEditNote`); a "Fetching data…" note sits on the chips row while an on-demand
  fetch runs).
- `hooks/` — `useDayNavigation` (pure calendar math: default today, ±1-day
  Prev/Next clamped to today, `select` for the date picker — exports the
  `circadianToday` / `shiftDay` / `clampToToday` helpers it's unit-tested on),
  `useKeyboardNav` (arrow keys).
- `theme/` — see below.

`App.tsx` wires it together and **owns the view state**: zoom selection, the
**view mode** (persisted to `localStorage['daystar-viewmode']`, like the theme),
and the **offset** (reset to 0 on day change). It computes the window dates, fetches
them with `useBundleWindow`, merges with `combineBundles`, and hides the header +
chips while zoomed. It also drives **on-demand fetching**: when the selected day
is missing a source it fires `useEnsureDay` **once per day per session** (an
`attemptedRef` set guards repeats) and `useEnsureStatus` polls until the job
settles, then invalidates the day index + bundles.

## Theming (dark by default)

**ECharts cannot read CSS variables**, so color has a single TS source of truth in
`theme/theme.ts` (`lightTheme` / `darkTheme`: event accents, stress bands, and a
`chart` chrome block) that is handed to the chart builders. The CSS layer is a
**parallel** token set driven by a `data-theme` attribute on `<html>`
(`index.css`: dark `:root` default + a `:root[data-theme="light"]` override).

- `ThemeProvider.tsx` / `themeContext.ts` — hold the mode (default **dark**;
  ignores OS), persist a manual choice to `localStorage['daystar-theme']`, and set
  `data-theme`. `useTheme()` exposes `{ mode, theme, toggle }`.
- A `<script>` in `index.html` applies the saved theme before first paint
  (no flash).
- The header ☀/☾ button toggles. Light mode is pixel-identical to the original
  Phase 1 look.

## Interactions

- **Day navigation** — the view **defaults to today** and ←/→ (or the header
  arrows) step by ±1 **calendar** day (no longer skipping data-less days); the
  **Next** arrow is **clamped to today** (no future). The header **date title is a
  button** that opens a date picker (`max=today`) to jump to any past day.
  Neighbors are prefetched for instant nav; changing day resets the offset.
- **View mode** — the **24h / 36h / 48h** selector widens the window, kept
  *centered* on the selected day (the extra hours split evenly before and after).
  36/48h windows pull in the neighbor day(s); the mode persists across sessions.
- **Anchor offset** — **◀ −3h / +3h ▶** slides the whole window earlier or later
  (±3h steps, clamped to ±12h); the middle button shows the current offset and
  resets it. Sliding earlier reveals a sleep that began before 04:00 (otherwise
  clipped at the left edge), pulling the prior day's bundle into view.
- **Hover (data lanes)** — a linked crosshair + unified tooltip showing HR / HRV /
  sleep stage / stress at the cursor (wall-clock labels stay correct across the
  04:00 boundary in wide/offset windows).
- **Hover (events lane)** — **decoupled** from the shared crosshair: each bar (and
  each food/coffee marker) has its own item-triggered tooltip listing its details;
  a merged food+coffee marker shows one combined popover. Overlapping bars resolve
  to the topmost (highest-precedence) one. (Implemented with global
  `tooltip.trigger: 'axis'` + the events/markers series' `tooltip.trigger: 'item'`,
  the events x-axis excluded from `axisPointer.link` with its pointer hidden.)
- **Click an event** → **zoom** (sleep/meditation/run/walk): x-axis becomes the
  event's start→end window; only the kind's lanes show (sleep → hypno/HR/HRV,
  meditation → HR/HRV, workout → HR), filling the height; y-axes autoscale. The day
  header + chips hide
  so the chart grows. **Esc**, the **← Back** control, or **changing day** exit;
  arrow-key day nav is disabled while zoomed.
- **Click to edit** — clicking a **Work bar**, a **Food/Coffee glyph**, a **Note
  glyph**, or a **Notes chip / popover row** opens the matching entry screen
  (Foods/Work/Notes) **pre-loaded with that record** in edit mode (via each screen's
  `initialEdit` prop, reusing its existing edit plumbing). The chart passes the
  clicked DTO up through `onEditWork`/`onEditFood`/`onEditNote`; the Notes chip also
  uses `onEditNote`.

## On-demand fetch / free-form navigation

The user no longer runs the assemble/import/bundle CLIs by hand to browse a day —
the UI drives the pipeline. When the selected day's `/days` entry is missing (the
day isn't in the index, or any of its `sources` flags is false), `App.tsx` calls
`POST /days/{date}/ensure`, which starts a background assemble+import job on the
backend (`daystar.orchestrator.ensure_day_data`); `useEnsureStatus` then polls
`GET /days/{date}/ensure` (~1s while `running`) and, when it settles, invalidates
`['days']` + `['bundle']` so the freshly-imported data flows into the view.

- **Auto-fetch is once per day per session** — an `attemptedRef` set in `App`
  guards against re-hitting the Oura API every time you revisit a day that
  legitimately has no data.
- The header **Refresh** (`⟳`) button **forces** a re-fetch of all three sources
  (`force: true`, bypassing the guard); it spins and disables while the job runs.
- A **"Fetching data…"** note shows on the chips row while a job is in flight; a
  failed job shows a short error note.
- **Only Oura is a true cloud fetch.** Apple and Stress just re-import whatever
  local files exist under `backend/workouts/` / `backend/stresscharts/`, so a
  source that produced nothing is a successful *empty* attempt, not an error —
  the day simply stays partially populated.

See the backend contract for the endpoints (`POST`/`GET /days/{date}/ensure`,
`EnsureStatusResponse`) and `CLAUDE.md` for the orchestrator.

## Conventions

- The **view-model is the unit-tested layer** (`*.test.ts` beside each module);
  the chart/React layer is verified by build + lint + eyeballing.
- ECharts works entirely in **circadian minutes** — never timestamps.
- Color lives in `theme/theme.ts` (mirrored by the `data-theme` CSS tokens); the
  view-model never bakes in color.
- Chart height is **viewport-driven**: `.app` is a definite-height (`100dvh`) flex
  column; the `.chart-card` flex-fills it (down to a `min-height` floor, 320px), a
  `ResizeObserver` (`hooks/useElementSize.ts`) measures it, and the builders scale
  their lanes to that height. `CHART_HEIGHT` / `ZOOM_CHART_HEIGHT` are the
  proportion baselines + fallbacks. Two CSS details are load-bearing for resize:
  `.app` uses a **definite** height (not `min-height`) and `.chart-card` uses
  **`overflow: hidden`** — together they stop the chart's explicit pixel height
  from feeding back and preventing shrink. A `min-width` (720px) on `.app` gives a
  horizontal floor (page scrolls rather than colliding the 48h tick labels).
- `ReactECharts notMerge` is used so the day (4 grids) ↔ zoom (1–3 grids) swap is clean.

## Run (from `frontend/`; backend must be up for the dev proxy)

```bash
npm install
npm run dev          # Vite dev server at http://localhost:5173
npm run build        # tsc -b + vite build
npm run lint         # eslint
npm run test         # vitest unit tests (view-model + viewWindow + zoom-layout)
npm run gen:types    # regenerate src/api/types.gen.ts from the live /openapi.json
```

CI regenerates `types.gen.ts` from an **offline** schema dump
(`python -m daystar.tools.dump_openapi`) and fails on any diff, then runs lint /
test / build (the `frontend` job in `.github/workflows/ci.yml`).

## Known follow-ups

- **Wide-window polish**: the X-axis keeps 3h ticks at 48h (16 labels — a bit
  dense), and the summary chips still reflect only the selected day in 36/48h
  windows (neighbor days aren't summarized).
- Phase 1 spec §10 leftovers: a details/overview **side panel**, a sleep
  **hypnogram strip** under the day-view sleep bar, and new event glyphs
  (work/meals/coffee — precedence slots reserved in `viewmodel/events.ts`).
