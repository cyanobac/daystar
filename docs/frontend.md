# Daystar Frontend (the day-view UI)

The single-user web **day view** under `frontend/`. It reads the bundle API and
renders one circadian day as a stacked multi-lane timeline, with a dark/light
theme, per-event hover detail, and click-to-zoom into a single event.

Stack: **React + Vite + TypeScript**, **Apache ECharts** (via `echarts-for-react`),
**TanStack Query** for data, **Vitest** for unit tests. Light/personal scale,
localhost-first.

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
/days ─▶ useDays ─▶ day navigation (←/→, only days with data, neighbor prefetch)
/days/{date}/bundle ─▶ useBundle ─▶ BundleResponse ─▶ view-model ─▶ ECharts option
```

`src/api/`: `client.ts` (fetch + contract type re-exports), `queries.ts`
(`useDays`, `useBundle`, `usePrefetchBundles`), `types.gen.ts` (generated).

## Layers

The codebase separates a **pure, unit-tested view-model** from the **chart/React**
assembly. ECharts never sees timestamps — only circadian minutes.

### `src/viewmodel/` — pure bundle → chart transforms (the tested core)

Each module has a `*.test.ts` beside it.

- `circadian.ts` — `toCircadianMinutes(ts, anchor)` (a plain diff from the anchor)
  and `formatCircadianLabel(min)` (→ wall-clock "HH:MM", handles values outside
  [0,1440]). Minute 0 = 04:00.
- `series.ts` — `expandSeries` (contract interval-series → `{t, value}` points,
  skipping nulls) and `buildMergedHr`/`buildMergedHrv` (the "Option C"
  highest-resolution-wins merge across event series + Apple background, with gap
  breaks).
- `hypnogram.ts` — `buildHypnogram` (each sleep's `series.stages` → stepped
  `[circadian-minute, code]` line, broken between sleep periods) and
  `STAGE_LABELS` (1=Deep, 2=Light, 3=REM, 4=Awake).
- `events.ts` — `buildTimelineEvents` → precedence-ordered `TimelineEvent`s
  (sleep < meditation < run < walk), each carrying clamped circadian `start`/`end`
  for drawing, raw `startTs`/`endTs` for the zoom window, and a `detail`.
- `eventDetails.ts` — `sleepDetail`/`sessionDetail`/`workoutDetail` → a
  `{title, rows}` listing only present fields, **durations as HH:MM** (plus
  distance/pace for workouts).
- `stress.ts` — `buildStressIntervals` → contiguous same-zone bands; `KNOWN_STRESS_ZONES`.
- `format.ts` — display helpers (`formatHoursMinutes`, `titleCase`, `formatDayTitle`).

The view-model is **theme-agnostic**: it returns semantic ids (`kind`, `zone`,
stage code) and color is applied in the chart/components from the active theme.

### `src/chart/` — ECharts assembly

- `buildDayOption.ts` — one ECharts `option` with **four stacked grids** on a
  shared circadian X-axis: hypnogram, HR, HRV (line lanes), and an events lane of
  overlapping precedence-ordered "fat bars". Linked crosshair + unified tooltip
  over the data lanes; full-height stress shading behind them. Exports
  `CHART_HEIGHT` and `ZOOM_CHART_HEIGHT`.
- `buildZoomOption.ts` — the zoom `option`: the selected event's time window
  across only its relevant lanes, y-axes autoscaled to the event. Reuses the
  day-wide series builders and just windows the X-axis.
- `zoomLayout.ts` (unit-tested) — pure `lanesForKind(kind)` and
  `computeLaneGrids(n, totalHeight)` (stack N lanes filling the height).
- `chartShared.ts` — helpers shared by both builders so they can't drift:
  `axisRange`, `nearestValue`, `windowMinMax`, and themed `xAxisFor` /
  `valueYAxis` / `stageYAxis` / `lineSeries` factories.
- `DayTimeline.tsx` — owns the ECharts instance; renders the day option or, when
  an event is selected (prop from `App`), the zoom option + a `← Back` bar.

### `src/components/`, `src/hooks/`, `src/theme/`

- `components/` — `DayHeader` (date title, ←/→ nav, theme toggle), `SummaryChips`
  (at-a-glance counts/totals; chips double as the events-lane legend).
- `hooks/` — `useDayNavigation` (←/→ over the days-with-data index),
  `useKeyboardNav` (arrow keys).
- `theme/` — see below.

`App.tsx` wires it together and **owns the zoom selection** so it can hide the
header + chips while zoomed.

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

- **Day navigation** — ←/→ (or the header arrows) move over days that have data;
  neighbors are prefetched for instant nav.
- **Hover (data lanes)** — a linked crosshair + unified tooltip showing HR / HRV /
  sleep stage / stress at the cursor.
- **Hover (events lane)** — **decoupled** from the shared crosshair: each bar has
  its own item-triggered tooltip listing that event's details. Overlapping bars
  resolve to the topmost (highest-precedence) one. (Implemented with global
  `tooltip.trigger: 'axis'` + the events series' `tooltip.trigger: 'item'`, the
  events x-axis excluded from `axisPointer.link` with its pointer hidden.)
- **Click an event** → **zoom**: x-axis becomes the event's start→end window; only
  the kind's lanes show (sleep → hypno/HR/HRV, meditation → HR/HRV, workout → HR),
  filling the height; y-axes autoscale to the event. The day header + chips hide
  so the chart grows. **Esc**, the **← Back** control, or **changing day** exit;
  arrow-key day nav is disabled while zoomed.

## Conventions

- The **view-model is the unit-tested layer** (`*.test.ts` beside each module);
  the chart/React layer is verified by build + lint + eyeballing.
- ECharts works entirely in **circadian minutes** — never timestamps.
- Color lives in `theme/theme.ts` (mirrored by the `data-theme` CSS tokens); the
  view-model never bakes in color.
- Chart heights are fixed constants (`CHART_HEIGHT`, `ZOOM_CHART_HEIGHT`).
- `ReactECharts notMerge` is used so the day (4 grids) ↔ zoom (1–3 grids) swap is clean.

## Run (from `frontend/`; backend must be up for the dev proxy)

```bash
npm install
npm run dev          # Vite dev server at http://localhost:5173
npm run build        # tsc -b + vite build
npm run lint         # eslint
npm run test         # vitest unit tests (view-model + zoom-layout)
npm run gen:types    # regenerate src/api/types.gen.ts from the live /openapi.json
```

## Known follow-ups

- A **CI type-drift check** on `types.gen.ts` (regenerate, fail on diff).
- **Tree-shake ECharts** (`echarts/core` + explicit registration) — prod bundle
  ~1.3 MB from the full import.
- **Responsive chart height** instead of fixed constants.
- Phase 1 spec §10 leftovers: a details/overview **side panel**, a sleep
  **hypnogram strip** under the day-view sleep bar, and new event glyphs
  (work/meals/coffee — precedence slots reserved in `viewmodel/events.ts`).
