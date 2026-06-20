# Plan: On-demand data fetching + free-form date navigation

> **Status: implemented** (PR #18, merged). This is the approved design record.
> One thing surfaced after merge: the orchestrator must run assembled payloads
> through `assembler/common.py:serialize_for_json` before handing them to the
> importers — the importers expect the JSON-on-disk shape (datetimes as ISO
> strings), and feeding in-memory datetimes crashed `import_sleeps`. Fixed
> directly on `main`.

## Context

Today, populating Daystar requires the user to run CLI commands by hand
(`assemble` → `import` → `bundle`) per source, per day. The web UI then only lets
you navigate among the days that already have data (`/days` returns the list, and
`useDayNavigation` steps by array index over it).

We want the UI to drive the pipeline instead:

- On load, default to **today** (a circadian day), and if data is missing, fetch
  it automatically.
- Allow navigation to **any** date via Next/Prev **and** a new clickable date
  picker in the header (clamped so you can't go past today).
- When landing on a day that's missing Oura, Apple, or Stress data, **attempt to
  fetch/assemble/import** the missing sources, then rebuild the bundle.

Decisions from the user:
- **Auto-fetch once per day per session**, plus a manual **Refresh** button that
  forces a re-fetch (avoids re-hitting the Oura API every time you revisit a
  genuinely data-less old day).
- **Background + poll**: the fetch endpoint starts a background job and returns
  immediately; the UI polls a status endpoint and refreshes when it finishes.
- **Clamp navigation to today** (no future dates).

**Important source reality (no question — a constraint to honor):** only **Oura**
is a true cloud fetch. **Apple** reads local export JSON in `backend/workouts/`
and **Stress** reads local CSVs in `backend/stresscharts/`. "Fetching" those just
re-imports whatever local files exist and gracefully no-ops when absent. The UI
copy and the orchestrator must treat a source that produced no data as a
successful (empty) attempt, not an error.

The bundle endpoint already builds on demand and returns an empty bundle (never
404) for a day with no data, and `/days` already exposes per-source booleans
(`oura`/`apple`/`stress`) — so the day-list gating is purely artificial and can be
removed.

---

## Backend

### 1. New orchestrator module — `backend/daystar/orchestrator.py`

A single reusable function that runs assemble→import for the requested sources of
one circadian day, mirroring the per-table calls the CLIs make. No new pipeline
logic — it composes existing pure functions found during exploration:

```python
def ensure_day_data(
    day: date,
    *,
    sources: list[str] | None = None,   # default: auto-detect missing
    force: bool = False,
    session: DbSession | None = None,   # opens its own transaction() if None
) -> dict:  # {"day", "fetched": [...], "sources": {oura,apple,stress}, "errors": {...}}
```

Behavior:
- Determine target sources: if `force`, all three; elif `sources` given, those;
  else auto-detect which of oura/apple/stress are currently absent for `day`
  (add a light `fetch_day_sources(session, day)` to `bundler/queries.py`, modeled
  on the existing `fetch_days_with_data` UNION but filtered to one day).
- **Oura** (`assembler/oura.py:assemble_oura(day, day)` → loop the returned
  day-keyed payloads, calling `import_sleeps` / `import_sessions` /
  `import_oura_metrics` from `importer/oura.py`, `do_delete=force`). Looping all
  returned keys naturally handles the crossover day the assembler emits.
- **Apple** (`assembler/apple.py:assemble_apple(day, day, workouts_dir())` →
  `import_workouts` / `import_apple_metrics`). Wrap in try/except
  `FileNotFoundError` → record as an empty (non-fatal) attempt.
- **Stress**: check `stresscharts_dir()/stress_zones_{day}.csv` exists; if so
  `parse_stress_csv` + `upsert_stress_samples` (from `importer/stress.py`).
- Commit (own transaction) unless a session was injected. Then return the status
  dict (re-read source presence for `sources`). Network/parse errors per source
  are caught and reported in `errors`, never raised, so one bad source doesn't
  sink the others.
- _(post-merge fix)_ Run each assembled payload through `serialize_for_json`
  before passing it to the importers — they consume the JSON-on-disk shape
  (datetimes as ISO strings, per `assembler/runner.write_payloads`); the
  orchestrator just skips the file round-trip.

Add a `workouts_dir()` helper to `core/paths.py` (mirroring `assemblies_dir` /
`bundles_dir` / `stresscharts_dir`) so the API process resolves the Apple export
dir to an absolute path regardless of cwd.

### 2. In-process job registry — `backend/daystar/api/jobs.py`

A thread-safe module-level dict keyed by day ISO string holding
`{status: "running"|"done"|"error", fetched, sources, error, started_at,
finished_at}`. Single-process uvicorn (dev) makes this sufficient; note the
limitation in a docstring. Helpers: `start(day)`, `get(day)`, `finish(day, result)`,
`fail(day, exc)`.

### 3. New routes — add to `backend/daystar/api/routers/days.py`

- `POST /days/{day}/ensure` (body `{force?: bool}`): reject days after today's
  circadian day (400). If a job is already running for `day`, return its status
  (202). Otherwise mark the job running, schedule a FastAPI `BackgroundTasks`
  task that calls `ensure_day_data(day, force=...)` (it opens its **own**
  `transaction()` — the request session is gone by then) and updates the
  registry, and return **202** `{day, status: "running"}`.
- `GET /days/{day}/ensure`: return the current registry entry (or
  `{status: "idle"}` if none).

Add `EnsureStatusResponse` / `EnsureRequest` schemas to `api/schemas.py`. These
new endpoints change the OpenAPI schema, so regenerate the frontend types
(`npm run gen:types`) and the FastAPI/golden tests' expectations.

### 4. Tests (`backend/tests/`)

- Unit-test `ensure_day_data` with `assemble_*` monkeypatched (no network): assert
  the right import functions are invoked and missing Apple/Stress files no-op.
- API tests for `POST`/`GET /days/{day}/ensure`: 202 + status transitions, the
  future-date 400, and the already-running passthrough.

---

## Frontend (`frontend/src/`)

### 5. Calendar-based navigation — `hooks/useDayNavigation.ts`

Replace index-over-`/days` stepping with calendar math:
- `day` defaults to **today** (local circadian day) when nothing is selected.
- `goPrev`/`goNext` = ±1 calendar day; `nextDay` is `null` when `day === today`
  (clamp). `select(day)` accepts any date (clamped ≤ today).
- The `/days` list is no longer a gate — keep passing it in, but use it only to
  look up per-source presence for the auto-fetch decision (below) and for
  prefetch hints.

### 6. API client + hooks — `api/client.ts`, `api/queries.ts`

- `client.ts`: add `ensureDay(day, { force })` → `POST /days/{day}/ensure` and
  `getEnsureStatus(day)` → `GET /days/{day}/ensure` (using the existing
  `postJson`/`getJson` helpers).
- `queries.ts`: add `useEnsureDay()` mutation and `useEnsureStatus(day, enabled)`
  query with `refetchInterval` while status is `running`. On the status flipping
  to `done`, invalidate `['days']` and `['bundle']` (reuse the existing prefix
  invalidation pattern) so the timeline + chips refresh.

### 7. Auto-fetch orchestration — `App.tsx`

- Keep a `useRef<Set<string>>` of days already auto-ensured this session.
- On day change: look up the day in the `/days` list. If the day is absent, or any
  of its `sources` booleans is false, and it isn't in the attempted set, add it
  and fire `useEnsureDay`. Then poll via `useEnsureStatus`; on completion,
  invalidate and let the bundle refetch.
- Surface a lightweight "Fetching data…" indicator (e.g., near the header/chips)
  while a job for the current day is `running`; show a brief error note if it
  ends in `error`.
- Scope: ensure targets the **selected** circadian day only. Multi-day view
  windows still fetch neighbor bundles as today; navigating to a neighbor will
  ensure it on demand.

### 8. Clickable date + Refresh — `components/DayHeader.tsx`

- Replace the `<h1>{formatDayTitle(day)}</h1>` with a button that opens a date
  picker. Use a native `<input type="date">` (with `max=today`) revealed on click
  — minimal, no new dependency — calling a new `onSelectDate(day)` prop wired to
  `nav.select`.
- Add a **Refresh** button that calls `useEnsureDay` with `{ force: true }`
  (bypasses the once-per-session guard) for the current day.
- Disable Next when `day === today`.

### 9. Frontend tests + codegen

- `npm run gen:types` after the backend schema changes (commit `types.gen.ts`).
- Unit-test the new `useDayNavigation` calendar/clamp math (the hook is pure
  enough to test like the existing `viewWindow.ts` tests).

---

## Critical files

- New: `backend/daystar/orchestrator.py`, `backend/daystar/api/jobs.py`,
  `frontend/src/hooks/useDayNavigation.test.ts`.
- Edit: `backend/daystar/api/routers/days.py`, `backend/daystar/api/schemas.py`,
  `backend/daystar/bundler/queries.py` (+`fetch_day_sources`),
  `backend/daystar/core/paths.py` (+`workouts_dir`),
  `frontend/src/hooks/useDayNavigation.ts`, `frontend/src/api/client.ts`,
  `frontend/src/api/queries.ts`, `frontend/src/App.tsx`,
  `frontend/src/components/DayHeader.tsx`, `frontend/src/api/types.gen.ts` (gen).
- Reused as-is: `assembler/oura.py:assemble_oura`, `assembler/apple.py:assemble_apple`,
  `importer/oura.py` + `importer/apple.py` per-table importers,
  `importer/stress.py:parse_stress_csv`/`upsert_stress_samples`,
  `bundler/builder.py:build_bundle`, `core/database.py:transaction`/`get_db`,
  `core/paths.py`, `core/circadian.py`.

## Docs

Update `CLAUDE.md` (new orchestrator module + `/days/{day}/ensure` routes + the
auto-fetch UI behavior), `README.md`, and `docs/frontend.md`. The dev process uses
a work branch + PR (`gh`).

## Verification

1. Backend: `cd backend && source .venv/bin/activate && pytest` (unit) and
   `pytest -m db` (the new ensure/orchestrator DB tests). `ruff check . && ruff format --check .`.
2. Schema drift: `daystar-dump-openapi` / `npm run gen:types` produce no
   uncommitted diff in CI.
3. End-to-end: start DB (`docker compose up -d`), `python -m daystar.api`,
   `cd frontend && npm run dev`. Open the app — it lands on **today**; with no
   data it shows "Fetching data…", runs the background job, and the chart/chips
   populate (Oura at least; Apple/Stress only if local files exist). Arrow to a
   prior day and confirm it ensures once; click **Refresh** to force a re-fetch;
   open the header date picker, pick an arbitrary past date, confirm it navigates
   + fetches; confirm Next is disabled on today and the picker can't pick the
   future.
4. `npm run lint && npm run test && npm run build` in `frontend/`.
