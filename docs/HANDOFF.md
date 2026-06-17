# Daystar — Session Handoff

_Last updated: 2026-06-16_

The "where we left off and what's next" note. The authoritative architecture
reference is `CLAUDE.md`; the per-day payload shape is `docs/bundle-contract.md`;
local-dev setup is in `README.md`. Past session records live in `docs/archive/`.

## Where Daystar stands (backend complete ✅)

The backend is built end-to-end — assemble → import → bundle → serve — tested,
documented, and CI-gated:

- **Three decoupled data sources**, each assemble → import → bundle:
  - **Oura** (cloud API): sleep, sessions, daily metrics/readiness.
  - **Apple Health** (exported JSON): workouts, daily HR, context.
  - **Stress** (OCR'd Oura "Daytime Stress" CSVs): 15-min zone samples (ad-hoc,
    `daystar-import-stress`).
- **Bundler** builds one semantic per-circadian-day JSON bundle from the DB — the
  v1 contract. Shape (events as DTOs, `series.{hr,hrv,motion,stages}` with
  `{start, interval_seconds, items, source}`, sleep classification, `summary`
  incl. physiology HR/HRV and stress rollups) is documented in
  **`docs/bundle-contract.md`** and pinned by a golden snapshot test.
- **Pooled, session-scoped DB layer** (`core/database.py`): lazy
  `mariadb.ConnectionPool`, `DbSession`, `transaction()`, and `get_db()` (the
  FastAPI dependency seam). See **`docs/db-layer.md`**.
- **FastAPI service** (`daystar/api/`): `GET /health`, `GET /days`,
  `GET /days/{date}/bundle`, `GET /days/{date}/summary`. Bundles are built **on
  demand** and the **full bundle ships in one response**. The bundle is an
  **enforced** contract (`api/schemas.py:BundleResponse`) exposed in OpenAPI, so
  the frontend can codegen TS types. See **`docs/api.md`**.
- **Tests + CI**: 103 unit + 30 DB (pytest; DB tests opt-in via `-m db` against
  `daystar_test`), plus a ruff lint/format gate. The bundle golden fixture doubles
  as the `BundleResponse` contract oracle. CI runs lint, unit, and db jobs.

See `docs/archive/HANDOFF_2026-06-16.md` for the full record of the Phase 8 work
(DB lifecycle refactor, API skeleton, data endpoints) and
`docs/archive/HANDOFF_2026-06-15.md` for how the core pipeline was built.

## Frontend — Phase 1 UI complete ✅

A single-user web **day view** now lives in `frontend/` (React + Vite + TypeScript
+ **Apache ECharts**, **TanStack Query**, **Vitest**). Design + milestones:
**`docs/plans/frontend/phase1_spec.md`**. CLAUDE.md has the architecture summary.

> **Phase naming:** the UI is tracked on its own **"Phase N UI"** track, separate
> from the backend phase numbers (the API skeleton + data endpoints were backend
> "Phase 8"). What shipped is **Phase 1 UI**; **Phase 2 UI** is next (below).

Built in staged milestones M0–M5, each committed separately:

- **M0** Scaffold — Vite/React/TS, TanStack Query, `/api` dev proxy, contract
  types **codegen'd from `/openapi.json`** (`npm run gen:types`).
- **M1** Day navigation + header — date title, ←/→ over `/days` (only days with
  data), neighbor prefetch, summary chips.
- **M2** HR lane — merged full-day HR (the "Option C" highest-resolution-wins
  merge), circadian X-axis with 3h rulers.
- **M3** HRV lane — second grid, linked crosshair, unified HR+HRV tooltip.
- **M4** Events lane — precedence-ordered "fat bar" custom series (sleep <
  meditation < run < walk) with R/W glyphs; events surface in the tooltip.
- **M5** Stress shading — full-height pastel zone bands behind HR/HRV.

The chart is **one ECharts instance** (3 stacked grids on a shared circadian
X-axis). The **view-model** (`src/viewmodel/`: circadian/series/events/stress) is
pure and unit-tested; the chart/React layer is verified by build + lint. Run from
`frontend/`: `npm install && npm run dev` (needs the backend up for the proxy).

## How to run (from `backend/`, venv active)

```bash
docker compose up -d                              # MariaDB on host port 3307
python -m daystar.assembler.oura --force <DAY>    # -> assemblies/oura/
python -m daystar.importer.oura  --force <DAY>    # -> DB
python -m daystar.assembler.apple --force <DAY>   # -> assemblies/apple/
python -m daystar.importer.apple  --force <DAY>   # -> DB
python -m daystar.importer.stress <DAY> [<END>]   # -> DB stress_samples (reads stresscharts/*.csv)
python -m daystar.bundler.build --summary <DAY>   # -> bundles/bundle_<DAY>.json
python -m daystar.tools.apply_schema              # apply schema.sql to the configured DB
python -m daystar.api                             # FastAPI dev server (same as daystar-api)
pytest                                            # offline unit tests
pytest -m db                                      # DB tests (need daystar_test; auto-skip otherwise)
ruff check . && ruff format --check .             # lint + format (CI gates on these)
```

API (default `127.0.0.1:8000`): `/health`, `/days`, `/days/{date}/bundle`,
`/days/{date}/summary`, plus `/docs` (Swagger) and `/openapi.json`.

```bash
# Frontend (separate shell, from frontend/; backend must be running)
cd frontend && npm install && npm run dev   # http://localhost:5173
npm run build && npm run lint && npm run test
```

## Next milestone — Phase 2 UI

**Goal:** make the day view interactive for exploration. Phase 1 UI established the
stack, the view-model layer, and the read-only multi-lane day view; Phase 2 builds
on it. None of this needs new backend data shapes — the bundle already carries
everything (per-event series, `series.stages`, full event payloads). Forward-compat
was kept in mind throughout (single `option`, precedence slots reserved).

Likely scope (from `docs/plans/frontend/phase1_spec.md` §10):

- **Event selection** (ECharts `dispatchAction` select) → a **details panel** (the
  selected event's DB fields) and an **overview panel** (all events for the day).
- **Zoom mode** — replace the HR/HRV lanes with a single chart of the selected
  event's HR / HRV / **hypnogram** (`series.stages`; verify the stage codes
  `1=deep…4=awake` against `docs/api-notes/oura.md` before labeling).
- **Sleep hypnogram** strip under the sleep bar; add **work / meals / coffee /
  notes** event glyphs (precedence slots already reserved in `viewmodel/events.ts`).

Smaller follow-ups worth doing along the way:

- **CI type-drift check** on `frontend/src/api/types.gen.ts` (regenerate from
  `/openapi.json` and fail if it differs), to enforce the contract end to end.
- **Tree-shake ECharts** — the prod bundle is ~1.3 MB (full ECharts import); using
  `echarts/core` with explicit component registration would cut it substantially.
  Cosmetic at personal scale.

## Carry-forward backend questions (revisit when they bite)

1. **Auth / CORS hardening.** Still localhost-first and permissive; revisit only
   for any non-localhost deploy.
2. **Payload granularity.** Full bundle ships in one response today. If the day
   view proves heavy, split the series behind narrower endpoints later.
3. **Build + cache / prebuilt serving.** On-demand builds are cheap at personal
   scale; add caching only if it ever becomes noticeably slow.
4. **`metrics.derived`.** The cross-source second-pass stats (z/mean7/std7) table
   exists but is not yet populated; `metrics.derived` is `null` in bundles.

## Environment facts

- `.env` lives at the **repo root** (not `backend/`); `config.py` loads it via `load_dotenv`.
- DB connects over TCP to **`127.0.0.1:3307`** (host `localhost` would use a unix socket — don't change it back).
- `daystar_dev` is the dev DB; **`daystar_test`** is the test DB on the same docker MariaDB. `conftest.py` forces `MARIADB_DATABASE=daystar_test` so tests can't touch dev data.
- API defaults: `API_HOST=127.0.0.1`, `API_PORT=8000`, `API_CORS_ORIGINS=http://localhost:5173`.
- Data endpoints are total over valid dates: `GET /days/{date}/bundle` returns 200
  for any valid day, including empty days (all `sources` false); `/days` is the
  navigation source of truth for which days actually have data.
- Commit attribution is disabled (`includeCoAuthoredBy: false`) — no Co-Authored-By / "Generated with" trailers.
- Gitignored data/artifact dirs: `backend/{assemblies,bundles,workouts,stresscharts}/`.
- Canonical days: `2026-02-27` (golden bundle fixture); `2026-02-26` carries the new sleep-series format in the dev DB.

## Gotchas / things to remember

- `schema.sql` is **database-agnostic** and idempotent (CREATE IF NOT EXISTS / DROP
  IF EXISTS). `apply_schema` splits on `;` — **don't put a `;` inside a comment**.
  `CREATE TABLE IF NOT EXISTS` won't alter existing columns; type changes need a
  manual `ALTER` on existing DBs.
- Circadian day = 04:00→04:00. Sleep keyed by **wake**, sessions/workouts by
  **start**, point-samples (HR, stress) by their own time. Every event table has a
  denormalized `day DATE`.
- The bundle is the contract: keep it semantic/timestamp-based; regenerate the
  golden (`DAYSTAR_REGEN_GOLDEN=1`) on intentional shape changes and review the
  diff. `BundleResponse` (strict top-level/summary, permissive event payloads)
  must evolve in lockstep with the builder — the golden round-trip test enforces
  this, so a shape change that skips the schema fails CI rather than reaching prod.
- The bundle golden fixture intentionally omits `generated_at` (wall-clock). API
  contract tests add a fixed value before validating through `BundleResponse`,
  rather than weakening the schema or changing the golden.
- `core/database.py` is pooled + session-scoped (see `docs/db-layer.md`). Reads
  take a `DbSession` first arg; writes go through `session.execute`/`execute_many`.
  Don't reintroduce connection-per-query. The pool is **lazy** — never build it at
  import time (the offline unit suite asserts this).
- API endpoints inject the DB with `Depends(get_db)`. Connection errors map to 503
  via `daystar/api/errors.py` (`OperationalError`/`InterfaceError`); query/
  constraint bugs surface as 500. New routers should reuse that convention.
