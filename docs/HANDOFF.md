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

## Next milestone — Phase 9: React/Vite frontend

**Goal:** a single-user web UI that consumes the stable bundle API. The backend
needs no new data shapes — the day view is already designed in
`docs/bundle-contract.md` (full-day HR/HRV panels with background + event
overlays, the Option C "merge in the renderer" contract, y-axis from
`summary.physiology`, event selection showing an event's own series, and a stress
lane). Day navigation comes from `GET /days`.

The next session should **design the frontend** before building. Decisions to
settle first:

- **Stack & location.** Confirm React + Vite + TypeScript; decide where it lives
  (`frontend/` at the repo root is the natural choice) and the package manager.
- **Type generation.** How TS types are derived from `/openapi.json` (e.g.
  `openapi-typescript`) and how that step is wired into dev/CI so the contract
  stays enforced end to end.
- **Data fetching / state.** Fetch-on-navigate vs. a query cache (e.g. TanStack
  Query); how the day index from `/days` drives navigation.
- **Charting.** Which library renders the HR/HRV/stage/stress lanes given the
  `{start, interval_seconds, items}` series convention and the renderer-side merge
  + downsampling the contract leaves to the client.
- **Dev wiring.** Vite dev proxy vs. relying on `API_CORS_ORIGINS`
  (`http://localhost:5173` is already allowlisted), and the local run story
  (frontend + API + DB together).
- **Scope of the first cut.** Likely: day picker (off `/days`) → day view
  rendering one `/days/{date}/bundle`, starting with the summary + HR panel before
  the full multi-lane view.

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
