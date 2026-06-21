# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code
in this repository.

## Overview

Daystar is a personal health/fitness data aggregator. It pulls sleep, meditation
sessions, and daily metrics from the **Oura** cloud API, workouts + heart-rate
data from **Apple Health** (exported as JSON files), and 15-minute **stress zones**
extracted from Oura app screenshots (CSV), then normalizes everything into a MariaDB
database keyed by a custom **circadian day**.

All Python code lives in the **`daystar` package** under `backend/daystar/`
(Python 3.12), installed editable via `backend/pyproject.toml`. All imports are
absolute from the package root (`from daystar.core... import ...`). A
**React/Vite/TypeScript frontend** (the interactive day view) lives under
`frontend/` and consumes the bundle API — see the **Frontend** section below and
the standalone spec **`docs/frontend.md`**.

Documentation is an essential aspect of Daystar. At the end of each session, 
update `README.md`, `CLAUDE.md`, and any other document that may have been
impacted by the changes made in that session.

The dev process is being switched over from one where changes were pushed  
directly to main, to one where changes are pushed to work branches and then
merged into main via a PR. `gh` is installed on the dev machine. Manage the 
work branch and PR creation process for the user.

## Pipeline architecture

Data currently flows through **three** pipeline stages, plus an API serving layer:

The **Oura and Apple pipelines are fully decoupled** — each source has its own
assemble and import entry point, writing to its own `backend/assemblies/<source>/`
directory. Run Oura daily (cheap API) and Apple every few days (manual export).

1. **Assembler** (`daystar/assembler/`) — fetches from a source and writes one
   normalized JSON file per day to `backend/assemblies/<source>/day_YYYY-MM-DD.json`.
   - `oura.py` (`assemble_oura`) → payload `sleep`, `sessions`, `metrics`, `readiness`
     via `fetch_oura.py` + `oura_client.py`.
   - `apple.py` (`assemble_apple`) → payload `workouts`, `context`, `daily_hr` from
     local Apple export JSON (default dir `backend/workouts/`, gitignored) via
     `fetch_apple.py`.
   - `runner.py` → shared CLI scaffolding (flags, summary, dry-run, `write_payloads`).
   - `common.py` → timestamp/array normalization (`to_naive_local`,
     `normalize_timeseries_array`, `normalize_daily_hr_block`, `serialize_for_json`).

2. **Importer** (`daystar/importer/`) — reads a source's assembled JSON files and
   upserts into MariaDB. `runner.py` opens one pooled `transaction()` for the run
   and loops over a date range, committing **per circadian day**; each per-table
   import function takes `(session, day, payload, do_delete=...)` and writes via
   the `DbSession` (`execute`/`execute_many`). Each source's entry point supplies
   its per-table importers:
   - `oura.py` → `import_sleeps`, `import_sessions`, `import_oura_metrics`.
   - `apple.py` → `import_workouts`, `import_apple_metrics` (+ `daily_hr_samples`).
   - `--force` deletes existing rows before re-inserting.
   - `stress.py` is the **3rd source** and the exception to the runner/`--force`
     model: it reads `backend/stresscharts/stress_zones_YYYY-MM-DD.csv`
     directly (no assemble step — the CSV is the assembled artifact) and buckets
     each 15-min point to its own circadian day. Because a chart spans the 04:00
     boundary (one file feeds two circadian days, one day draws from two files),
     it does an **idempotent additive upsert on `sample_ts` (last-wins)** into
     `stress_samples` — never a destructive day-delete, so `--force` is a no-op.

3. **Bundler** (`daystar/bundler/`) — reads the imported DB state and writes one
   semantic JSON bundle per circadian day to `backend/bundles/bundle_YYYY-MM-DD.json`.
   - `build.py` (`build_bundle`) → cross-source day payload with semantic events,
     per-source metrics, `timeseries.daily_hr_samples` + `timeseries.stress_samples`,
     and summary metadata (incl. a derived `summary.stress` zone rollup).
   - `runner.py` → CLI scaffolding mirroring the assembler/importer flags.
   - This is the contract layer meant to feed the future API/frontend; it should
     stay timestamp-based and avoid old TUI bin/renderer assumptions. The bundle
     shape + conventions (series `{start, interval_seconds, items, source}`, the
     HR/HRV "merge in the renderer" contract, sleep classification, summary) are
     documented in **`docs/bundle-contract.md`**.

4. **API** (`daystar/api/`) — a FastAPI app factory + router package that serves
   the bundled/DB-backed data over HTTP.
   - `main.py` → `create_app()` + module-level `app`, shared exception handlers,
     CORS, and router registration.
   - `routers/health.py` → `GET /health`, using `Depends(get_db)` to exercise the
     pooled DB seam and report readiness (200 when the DB is reachable, 503 when
     a DB connection cannot be established).
   - `routers/days.py` → `GET /days`, `GET /days/{day}/bundle`, and
     `GET /days/{day}/summary`. Data endpoints build bundles **on demand** via
     `build_bundle(day, session=db)` and expose the enforced
     `api/schemas.py:BundleResponse` contract in OpenAPI. Also the **on-demand
     fetch** pair `POST /days/{day}/ensure` (202; rejects future circadian days
     with 400) and `GET /days/{day}/ensure` — the UI's hook for assembling +
     importing a day's missing sources without the user running CLIs. `POST`
     starts a `BackgroundTasks` job that calls
     `daystar.orchestrator.ensure_day_data(day, force=…)` (it opens its **own**
     `transaction()` — the request session is gone by then) and records the
     outcome in the in-process `api/jobs.py` registry (keyed by day; a re-`POST`
     while a job runs is a no-op that returns the running status); `GET` returns
     `EnsureStatusResponse` (`idle`/`running`/`done`/`error` + `fetched`/
     `sources`/`errors`). The frontend fires the POST then polls the GET.
   - `orchestrator.py` (package top level, not under `api/`) →
     `ensure_day_data(day, *, sources=None, force=False, session=None)` composes
     the existing assemble + per-table import functions for **one circadian
     day**: Oura (`assemble_oura` → `import_sleeps`/`import_sessions`/
     `import_oura_metrics`), Apple (`assemble_apple(…, workouts_dir())` →
     `import_workouts`/`import_apple_metrics`, `FileNotFoundError`-tolerant), and
     Stress (`parse_stress_csv`/`upsert_stress_samples` if the CSV exists). With
     no `sources`/`force` it auto-detects which sources are missing for the day
     via `bundler/queries.py:fetch_day_sources`. **Only Oura is a true cloud
     fetch**; Apple/Stress just re-import whatever local files exist (a source
     that produced nothing is a successful empty attempt, not an error). Per-
     source failures are caught and reported in the returned `errors` map so one
     bad source never sinks the others.
   - `routers/foods.py` → the foods quick-entry CRUD (the first user data-entry
     path): `GET /food-types`, `GET /foods?limit=&offset=`, `POST /foods` (201,
     bad `food_id` → 400), `PUT /foods/{id}` (200; 404/400), `DELETE /foods/{id}`
     (204/404). DB helpers live in
     `api/foods_queries.py` (session-first, reusing the `foods JOIN food_types` +
     signed-TINYINT score cast from `bundler/queries.py`); responses reuse
     `bundler/normalize.py:normalize_food_event` and the `FoodTypeDTO` /
     `FoodCreateRequest` / `FoodEventDTO` schemas.
   - `routers/work.py` → the same CRUD shape for **work sessions** (the second
     user data-entry path, mirroring foods): `GET /work-types`,
     `GET /work-sessions?limit=&offset=`, `POST /work-sessions` (201, bad
     `type_id` → 400), `PUT /work-sessions/{id}` (200; 404/400),
     `DELETE /work-sessions/{id}` (204/404), plus `GET /work-sessions/open` (the
     single `end_ts`-NULL session, or `null`). Helpers in `api/work_queries.py`
     (session-first; `work_sessions JOIN work_types`, no signed cast); responses
     reuse `normalize.normalize_work_session` and the `WorkTypeDTO` /
     `WorkCreateRequest` / `WorkSessionDTO` schemas. Work sessions are duration
     events — `end_ts` is nullable (a missing end = an open session); the entry
     screen prefills an open session on mount (End=now) so one Update completes it.
   - `routers/notes.py` → the **third** user data-entry path (a point event like
     foods): `GET /notes?limit=&offset=`, `POST /notes` (201), `PUT /notes/{id}`
     (200; 404), `DELETE /notes/{id}` (204/404). Helpers in `api/notes_queries.py`
     (session-first; `notes JOIN note_content`). Notes have **no catalog** —
     `note_content` holds each note's own body (`VARCHAR(240)`), so creating a
     note is a **two-table insert** (`note_content` → `notes`) and deleting it
     removes the owned content row too (no FK/400 path). `note_type` is a fixed
     enum exposed as the **labels** `day`/`week`/`month`/`year` (mapped to the
     stored `TINYINT` 0–3 via `bundler/normalize.py:NOTE_TYPE_BY_CODE`/`_BY_LABEL`,
     which `normalize_note` also uses); bad `note_type`/over-length `content` are
     rejected by pydantic (422). Reuses `normalize.normalize_note`, the existing
     `NoteDTO`, and the new `NoteCreateRequest` (`ts`, `note_type: Literal[…]`,
     `content`) schemas.
   - `__main__.py` → dev server entry point (`python -m daystar.api` /
     `daystar-api`) running uvicorn with reload driven by `DEBUG`.

All current CLIs share the same flag shape (`core/cli_helpers.py:parse_pipeline_flags`):
`[--force] [--summary] [--dry-run] [--verbose] [START [END [PATH]]]` (Oura takes no
PATH, and the bundler uses `OUTDIR` instead of a source path). With no dates they
default to today; one date means a single day; `END` is inclusive.

`daystar/core/` holds shared infrastructure: `database.py` (a **pooled,
session-scoped** MariaDB layer — see `docs/db-layer.md`), `circadian.py`,
`cli_helpers.py`, `paths.py` (`assemblies_dir`, `bundles_dir`, `stresscharts_dir`,
`workouts_dir`),
and `logging_setup.py`.

`database.py` exposes: a **lazily built** `mariadb.ConnectionPool`;
`get_connection()` (borrow a pooled connection, rolled back + returned to the
pool on exit); `DbSession` (a unit of work over one connection —
`query`/`execute`/`execute_many`); `transaction()` (a `DbSession` that commits on
clean exit, rolls back on error); `get_db()` (a generator yielding a `DbSession`,
the FastAPI `Depends` injection seam); and back-compat `db_query`/`db_execute`/
`db_execute_many`/`db_insert` helpers (each its own short transaction). The
bundler builds a day on one connection (`build_bundle(day, *, session=None)`
opens its own or uses an injected one); query functions take the session as their
first argument.

## Frontend (the day-view UI)

A single-user web **day view** under `frontend/` (React + Vite + TypeScript +
**Apache ECharts**, **TanStack Query** for data, **Vitest** for unit tests). It
consumes the bundle API through Vite's dev proxy (`/api/*` → `127.0.0.1:8000`) and
stays locked to the contract via TS types **codegen'd from `/openapi.json`** with
`openapi-typescript` (`npm run gen:types` → `src/api/types.gen.ts`, committed). The
**standalone UI spec is `docs/frontend.md`**; the original design plan is
`docs/plans/frontend/phase1_spec.md`.

The view is one ECharts instance: **four stacked grids on a shared circadian
X-axis** — hypnogram, HR, HRV (line lanes) and an events lane of overlapping
precedence-ordered bars (**Work** drawn first/underneath, then sleep < meditation
< run < walk) plus a **thin top marker strip** of **Food/Coffee/Note glyphs**
(`F`/`C`/`N`, grouped + staggered within their own kind when logged within 15 min,
combined popover incl. food score / note text) — each glyph's **left edge** sits at
its start time (group members tile to the right) — with full-height stress shading
and a linked crosshair. The X-axis uses **12-hour
`am`/`pm` labels**, **Day Separator** lines run continuously through all lanes (and
the gaps between them) at each **midnight** (heavier than the 3h grid), and a
**day/date row** under the time labels names each
calendar day (`Fri 2026-05-29`, or `Fri` when narrow). **Dark mode is the
default** (toggle in the header); **hovering** an event/marker shows its detail
(tooltips wrap at ~40ch); **clicking** a *zoomable* event (sleep/meditation/run/
walk) **zooms** into its time window. Clicking a **Work bar**, **Food/Coffee
glyph**, **Note glyph**, or **Notes chip** instead opens the matching entry screen
**pre-loaded for editing**. The window can be **widened** (24h / 36h
/ 48h, centered on the selected day) and **offset** earlier/later (±3h steps,
clamped ±12h) to frame a sleep that crosses the 04:00 boundary — a **`ViewWindow
{ anchor, minutes }`** (from `state/viewWindow.ts`) is threaded to the builders
instead of the old hardcoded `bundle.day_start` anchor + 1440-minute width. Such
windows span **2–4 circadian days**, fetched in parallel (`useBundleWindow`) and
merged into one synthetic bundle (`viewmodel/combineBundles.ts`). See
`docs/frontend.md` for the full behavior.

**Navigation is free-form and self-fetching** (no longer gated to days that have
data). `useDayNavigation` is pure calendar math: it **defaults to today's
circadian day**, steps Prev/Next by ±1 calendar day (Next **clamped** to today,
no future), and the header **date title is a button** that opens a native
`<input type="date">` (`max=today`) to jump to any past day. When the day lands on
one whose `/days` entry is missing (or has any false source flag), `App.tsx`
fires `useEnsureDay` (→ `POST /days/{day}/ensure`) **once per day per session**
(an `attemptedRef` set guards repeats) and `useEnsureStatus` polls
`GET /days/{day}/ensure` until it settles, then invalidates `['days']` +
`['bundle']` so the freshly-imported data flows in. A header **Refresh** button
(`⟳`) forces a re-fetch (`force: true`, bypassing the once-per-session guard); a
"Fetching data…" note shows on the chips row while a job runs.

Structure (`frontend/src/`):
- `api/` — `client.ts` (fetch + contract type re-exports; `getJson`/`postJson`/
  `deleteJson` + the `food*` methods), `queries.ts` (TanStack hooks: `useDays`,
  `useBundle`, `useBundleWindow` (multi-day `useQueries`), neighbor prefetch;
  foods: `useFoodTypes`/`useRecentFoods` + the `useCreateFood`/`useUpdateFood`/
  `useDeleteFood` **mutations**, which invalidate `foods-recent` **and**
  `['bundle', …]` so the timeline + chips refresh; work: the parallel
  `useWorkTypes`/`useRecentWorkSessions`/`useOpenWorkSession` +
  `useCreate/Update/DeleteWorkSession`; notes: `useRecentNotes` +
  `useCreate/Update/DeleteNote` (no catalog/open hooks), invalidating
  `['notes-recent']` + `['bundle']`), `types.gen.ts` (generated).
- `state/` — `viewWindow.ts` (pure, tested): view-mode + offset math
  (`windowMinutes`, `centeringOffsetMin`, `clampOffsetHours`, `effectiveAnchor`,
  `windowDates`) and the `ViewWindow` type.
- `viewmodel/` — pure **bundle → chart** transforms (the tested core), each with a
  `*.test.ts`: `circadian.ts` (minutes-from-anchor + 12h `am`/`pm` axis labels;
  `midnightMinutes` + `daySegments`/`formatDayShort`/`formatDayLong` feed the Day
  Separators and the day/date row; ECharts never sees timestamps), `series.ts` (`expandSeries`; `buildMergedHr`/`buildMergedHrv` —
  Option C highest-resolution-wins merge), `hypnogram.ts` (stepped sleep stages),
  `events.ts` (precedence-ordered `TimelineEvent` bars incl. Work + `buildFoodMarkers`
  flat food/coffee `FoodMarker`s + `buildNoteMarkers` `NoteMarker`s — one per glyph,
  grouped within 15 min via the shared `groupWithin` helper;
  `isZoomableKind` gate; work bars carry their `source` DTO for click-to-edit),
  `eventDetails.ts` (per-kind `{title, rows}` incl. `workDetail`/`foodGroupDetail`
  with food score, durations HH:MM), `stress.ts`,
  `combineBundles.ts` (merge N adjacent-day bundles for a multi-day window),
  `format.ts`. Builders take an explicit `anchor: Date` (+ window width for the
  clamped ones), not `bundle.day_start`. **Theme-agnostic** — returns
  `kind`/`zone`/stage ids, not colors.
- `chart/` — `echarts.ts` (tree-shaken `echarts/core` build: line/custom charts,
  grid/tooltip/axisPointer components, canvas renderer — register new chart
  features here), `buildDayOption.ts` (the day option; x-axis max =
  `window.minutes`; lane `LAYOUT` scaled to a measured `height`, with the
  inter-grid gaps + margins clamped to a minimum so the bold lane name labels
  (`HR`/`HRV`/`Sleep`/`Events`) never collide as the viewport shrinks),
  `buildZoomOption.ts` (the zoom option; also height-parametric), `zoomLayout.ts`
  (pure, tested: `lanesForKind` + `computeLaneGrids`), `chartShared.ts`
  (axis/series factories + `axisRange`/`nearestValue`/`windowMinMax` shared by both
  builders), `DayTimeline.tsx` (renders via `echarts-for-react/lib/core` + the
  tree-shaken instance; a `ResizeObserver` (`hooks/useElementSize.ts`) measures the
  flex-filled chart card so the chart fills the viewport).
- `components/` (`DayHeader` — one uniform-height control row: date-picker button,
  ←, ±3h offset steps, →, then a compact offset reset (kept right of → so buttons
  never shift), a **View Mode** dropdown (labelled with the active mode, 24/36/48h),
  a **Custom** dropdown opening the +Foods/+Work/+Note entry screens, Refresh, theme
  toggle; `MenuButton` (the reusable click-to-open popup menu used for View
  Mode/Custom), `SummaryChips` — Sleep/Meditation/Workouts/**Work**/**Food**/
  **Coffee**/Stress/**Notes** chips doubling as the events-lane legend; the
  **Notes** chip has a CSS hover popover (`.chip-popover`) showing the day's note
  text(s), clickable to edit (`onEditNote`); **foods quick-entry**: `FoodsEntry`
  (the full-screen
  log form + paged recent list; rows **Edit** (load into the form, Submit→Update,
  disabled until changed) / **Delete** / **Copy**), `FoodCombobox` (searchable,
  from-scratch picker with keyboard nav), `RecentFoodsList`; the parallel **work
  entry** trio `WorkEntry` (outer resolves the open session, inner form) /
  `WorkTypeCombobox` / `RecentWorkSessionsList` (Date+Start+End span, blank End =
  open session, end<start crosses midnight; an open session auto-loads to
  complete); the parallel **notes entry** trio `NotesEntry` / `NoteTypeSelect`
  (a plain Day/Week/Month/Year `<select>`, no catalog combobox) /
  `RecentNotesList` (Date/Time/Type/free-text body via a 240-char textarea) — all
  three screens share neutral `.entry-*` / `.recent-*` CSS), `hooks/`
  (`useDayNavigation`,
  `useKeyboardNav`), `theme/` (`theme.ts` light/dark palettes, `ThemeProvider.tsx`
  + `themeContext.ts`).
- `viewmodel/foods.ts` — the tested foods helpers (`nowDateTime`, `toStartTs`,
  `filterFoodTypes` sort+substring, `truncateDetails`, `splitNaiveTs`,
  `resetFormKeepingDateTime`, `copyIntoForm`, `editFormFromFood`, `formsEqual`,
  `initialFormState`). `viewmodel/work.ts` — the parallel work helpers (reusing
  `nowDateTime`/`truncateDetails`/`splitNaiveTs`), incl. `toStartEndTs` (the
  start+end → naive-ISO span with next-day/cross-midnight + blank-end-is-open
  logic) and `workEntryInit` (the open-session-resume initial form state).
  `viewmodel/notes.ts` — the parallel notes helpers (reusing
  `nowDateTime`/`toStartTs`/`splitNaiveTs`/`truncateDetails`), incl. the
  `NOTE_TYPES`/`DEFAULT_NOTE_TYPE` period enum, `initialNoteFormState`,
  `copyIntoNoteForm`, `editNoteFormFromNote`, and `noteFormsEqual`.
- `App.tsx` owns the view state: zoom selection, view mode (persisted to
  `localStorage['daystar-viewmode']`), offset (reset to 0 on day change), and
  `showFoodsEntry` / `showWorkEntry` / `showNotesEntry` (full-screen swaps to the
  Foods/Work/Notes entry screens, mirroring the zoom swap; opened from the header
  **Custom** dropdown, or pre-loaded for editing from a day-view click). Each also
  has a `*Edit` target (the clicked DTO, or null for add-mode).

Conventions: **ECharts can't read CSS variables**, so color is a single TS source
of truth in `theme/theme.ts` (handed to the chart) mirrored by a `data-theme` CSS
token set (`index.css`); keep the two in sync. The view-model is the unit-tested
layer while the chart/React layer is verified by build + lint + eyeballing. Run
from `frontend/`.

## The circadian day (central design concept)

Events are bucketed into a **04:00→04:00 "circadian day"**, not a calendar day.
See `docs/adr/0001-circadian-day.md`. Rules implemented in `core/circadian.py`:
- **Sleep**: assigned by *wake time* (pass `start_ts=None, end_ts=waketime`).
- **Sessions/workouts**: assigned by *start time* (pass `start_ts=start, end_ts=None`).
- Anything before 04:00 belongs to the previous calendar day.

Every event table has a denormalized `day DATE` column (the circadian day) so the
DB can fetch a day's timeline without timestamp math. Preserve this invariant when
adding tables or importers.

## Commands

```bash
# Full dev stack in one step (db + api + frontend) — see Docker section below
docker compose up                # db (3307), api (8000), Vite HMR web (5173)

# Or just the database (when running api/frontend from the host venv/npm)
docker compose up -d dev-db      # MariaDB on host port 3307

# Python env + editable install (run from backend/)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Stage 1: fetch + assemble JSON (run from backend/, venv active)
python -m daystar.assembler.oura                       # Oura, today
python -m daystar.assembler.oura --summary 2025-10-01 2025-10-31
python -m daystar.assembler.apple 2026-02-14           # Apple, single day
python -m daystar.assembler.apple --dry-run --verbose 2026-02-10 2026-02-13

# Stage 2: import assembled JSON into the DB (per source)
python -m daystar.importer.oura --force 2026-02-14
python -m daystar.importer.apple --force 2026-02-14

# Stage 2 (3rd source): import extracted stress CSVs (ad-hoc; idempotent upsert)
python -m daystar.importer.stress 2026-02-19            # one chart file
python -m daystar.importer.stress --summary 2026-02-07 2026-02-28

# Stage 3: build semantic per-day bundles from the DB
python -m daystar.bundler.build --summary 2026-02-27
python -m daystar.bundler.build --force 2026-02-26 2026-02-28

# API dev server
python -m daystar.api
daystar-api

# Tests (run from backend/, venv active)
pytest                 # fast offline unit tests (default; DB tests deselected)
pytest -m db           # DB integration tests (auto-skip if daystar_test absent)
```

```bash
# Frontend (run from frontend/; backend must be running for the dev proxy)
cd frontend
npm install
npm run dev            # Vite dev server at http://localhost:5173
npm run build          # tsc -b + vite build
npm run lint           # eslint
npm run test           # vitest unit tests
npm run gen:types      # regenerate src/api/types.gen.ts from the live /openapi.json
```

## Docker / deployment

The whole stack runs from **three compose files** so one command replaces the old
three-step startup (DB docker + `daystar-api` + `npm run dev`):

- **`docker-compose.yml`** (base) — the `dev-db` (MariaDB) + `api` (FastAPI/uvicorn)
  services shared by dev and prod. The api container reaches the DB over the compose
  network at **`dev-db:3306`** via `MARIADB_HOST`/`MARIADB_PORT` set in the service
  `environment:` (overriding the `.env` values, which target the host-mapped
  `127.0.0.1:3307` that host-side CLIs use). The `web` service is **not** in the base
  — it differs fundamentally between dev (Vite/HMR) and prod (nginx static), so each
  override defines its own.
- **`docker-compose.override.yml`** (dev; auto-loaded by `docker compose up`) —
  bind-mounts `./backend` over the editable install and runs `uvicorn … --reload`,
  publishes `8000`/`3307`, and adds a **`web`** service (`node:22-alpine`) running
  the **Vite dev server** with HMR on `5173`, its proxy targeting `http://api:8000`
  via `VITE_API_TARGET`. Edits to `.py`/`.tsx` reload live, no rebuild.
- **`docker-compose.prod.yml`** (deploy override) — adds the **nginx** `web`
  (`./frontend` multi-stage build: static SPA + `/api/*` reverse-proxy to `api`,
  single origin/no CORS), `restart: unless-stopped`, and persistent volumes for the
  backend data dirs. Deploy with:
  `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
  TLS/domain (e.g. a Caddy front for the Hetzner VM) is deliberately deferred.

`backend/Dockerfile` (`python:3.12-slim`, compiles the `mariadb` connector) and
`frontend/Dockerfile` (node build → nginx serve, with `frontend/nginx.conf`) back
the images. **DB host is configurable**: `config.py:MARIADB_HOST` (default
`127.0.0.1` keeps host-side CLIs working). The data dirs (`assemblies`, `bundles`,
`backups`, `workouts`, `stresscharts`) are bind-mounted in dev and volume/bind-mounted
in prod. **CI is unaffected** — it builds the package/frontend directly, not via
compose.

Dependencies and console-script entry points (`daystar-assemble-oura`,
`daystar-assemble-apple`, `daystar-import-oura`, `daystar-import-apple`,
`daystar-import-stress`, `daystar-build-bundle`, `daystar-apply-schema`,
`daystar-dump-openapi`, `daystar-backup-custom-tables`,
`daystar-restore-custom-tables`, `daystar-api`) are
declared in `backend/pyproject.toml`; `requirements.txt` is a legacy pinned
freeze.

`daystar.tools.backup_custom_tables` / `restore_custom_tables` dump and reload
the **user-entered custom tables** (food_types, work_types, note_content, foods,
work_sessions, notes — the sources with no assembler/importer) to/from JSON in
the gitignored `backend/backups/`. They share `tools/_custom_tables.py:TABLES`
(parent-before-child insert order); restore runs in one `transaction()` and
parses ISO timestamps back to datetimes. `food_types.id` is **AUTO_INCREMENT**
(Coffee seeded as id 1, special-cased by the UI); the user no longer hand-assigns
food ids.

`daystar.tools.dump_openapi` prints the FastAPI OpenAPI schema to stdout by
calling `app.openapi()` in-process — **no server, no DB** (the pool stays lazy).
CI uses it to regenerate `frontend/src/api/types.gen.ts` offline and fail on drift
(the `frontend` job in `.github/workflows/ci.yml`, which also runs the frontend
lint/test/build).

**Lint/format**: `ruff` is configured in `backend/pyproject.toml`
(`[tool.ruff]`). Run from `backend/`: `ruff check .` (lint) and `ruff format .`
(format); CI gates on `ruff check .` + `ruff format --check .`. The formatter
owns line width (E501 is disabled in lint, since it only nags about
strings/docstrings the formatter can't split).

**Tests** (pytest, config in `backend/pyproject.toml`) live in `backend/tests/`
mirroring the package layout. Offline unit tests run by default; DB tests are
marked `@pytest.mark.db` and run against a separate **`daystar_test`** database
(provision: `CREATE DATABASE daystar_test` + grant the daystar user; the
`db_cursor` fixture applies `schema.sql` and rolls back each test, and skips if
the DB is unreachable). `tests/conftest.py` forces `MARIADB_DATABASE=daystar_test`
so tests can never touch the dev DB. CI (`.github/workflows/ci.yml`) runs the
unit job and a DB job with a MariaDB service. API schema drift is pinned by the
FastAPI tests plus the bundle golden fixture, which now acts as the contract
oracle for `BundleResponse`.

## Conventions & gotchas

- **Imports are absolute from the package root**: `from daystar.core... import ...`,
  `from daystar.config import settings`. Always run as a module
  (`python -m daystar.<pkg>.main`) from `backend/` with the venv active. Don't add
  `sys.path` hacks or bare `from core...` imports.
- **Secrets** live in `.env` (loaded once by `daystar/config.py` via `settings`).
  Required keys: `MARIADB_*`, `MARIADB_PORT`, `OURA_TOKEN`, `LOCAL_TZ`, `DEBUG`.
  Optional: `MARIADB_POOL_SIZE` (connection pool size, default 5), `API_HOST`
  (default `127.0.0.1`), `API_PORT` (default `8000`), and
  `API_CORS_ORIGINS` (comma-separated, default `http://localhost:5173`). Copy
  `.env.example` to start. The DB listens on **3307** on the host.
- **DB access is pooled + session-scoped** (`core/database.py`, see
  `docs/db-layer.md`): a lazily built connection pool, a `DbSession` unit of work,
  `transaction()` (commit/rollback), and `get_db()` (the FastAPI injection seam).
  Use `127.0.0.1` (never `localhost` → unix socket). The connector's
  `pool_reset_connection` is **off** (it corrupts pending transactions in 1.1.14);
  `get_connection()` rolls back on return instead. The pool must never be built at
  import time — the offline unit suite depends on it.
- **Schema is the source of truth, not migrated**: `database/schema.sql` holds the
  full schema with idempotent statements (`CREATE TABLE IF NOT EXISTS`, and
  transitional `DROP TABLE IF EXISTS`). Apply changes by editing this file and
  re-running it against the DB with `python -m daystar.tools.apply_schema`
  (console script `daystar-apply-schema`), which reports created/dropped tables.
  There is no versioned migration tool.
- **Per-source metrics tables**: daily metrics live in `oura_metrics` and
  `apple_metrics` (split by source), plus `derived_metrics` for the cross-source
  second-pass stats (z/mean7/std7), which is created but not yet populated.
- **Stress samples**: `stress_samples` (raw timestamped 15-min zone points,
  modeled on `daily_hr_samples`, `UNIQUE(sample_ts)`) is the single source of
  truth for stress. The 96-bin grid and per-day rollup are now **derived** 
  (`summary.stress` in the bundler), never stored.
- **Bundles are DB-derived artifacts**: `backend/bundles/` holds per-day
  cross-source JSON payloads built from the imported tables. Keep this contract
  semantic and timestamp-based; do not reintroduce pre-rendered TUI/chart shapes.
- **Oura API quirks** (see `docs/api-notes/oura.md`): Oura uses its own 6 PM
  "sleep day" rule, returns naps alongside primary sleep on the same `day`, and
  treats `end_date` as effectively exclusive — code must compensate.
- **Timestamps** are stored as naive local datetimes; conversion happens in
  `daystar/assembler/common.py:to_naive_local` using `LOCAL_TZ`.
- **Logging**: library modules use `logging.getLogger(__name__)` for diagnostic
  output; CLI entry points and the FastAPI app factory call
  `core/logging_setup.py:configure_logging()` once at startup. Level is DEBUG
  when `--verbose` is passed or `DEBUG=true` in the env, else INFO; logs go to
  stderr. Genuine user-facing CLI output (`--summary` / `--dry-run` reports,
  `--help`, usage/arg errors) stays as `print()` on stdout.
