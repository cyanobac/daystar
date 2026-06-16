# Daystar — Session Handoff

_Last updated: 2026-06-16_

The "where we left off and what's next" note. The authoritative architecture
reference is `CLAUDE.md`; the per-day payload shape is `docs/bundle-contract.md`.
Past session records live in `docs/archive/`.

## Where Daystar stands (solid core ✅)

The backend core is built, tested, documented, and CI-gated:

- **Three decoupled data sources**, each assemble → import → bundle:
  - **Oura** (cloud API): sleep, sessions, daily metrics/readiness.
  - **Apple Health** (exported JSON): workouts, daily HR, context.
  - **Stress** (OCR'd Oura "Daytime Stress" CSVs): 15-min zone samples (ad-hoc,
    `daystar-import-stress`).
- **Bundler** builds one semantic per-circadian-day JSON bundle from the DB
  (`daystar/bundler/`), the v1 contract meant to feed the API/frontend. Its shape
  — events as DTOs, `series.{hr,hrv,motion,stages}` with `{start, interval_seconds,
  items, source}`, sleep classification, `summary` (incl. physiology HR/HRV and
  stress rollups) — is documented in **`docs/bundle-contract.md`** and pinned by a
  golden snapshot test.
- **Tests + CI**: 85 unit + 14 DB (pytest; DB tests opt-in via `-m db` against
  `daystar_test`), plus a ruff lint/format gate. CI runs lint, unit, and db jobs.

See `docs/archive/HANDOFF_2026-06-15.md` for the full record of how this was built
and the key contract decisions (HR Option C, stress design, sleep series, etc.).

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

## Phase 8 status — API contract and first data endpoints landed

**Goal:** expose the bundle contract over HTTP so a later React/Vite sprint has a
typed, stable API to build against. The bundler already produces the exact payload
the frontend needs; Phase 8 is mostly about *serving* it well (typed contract,
proper DB lifecycle) rather than inventing new data shapes.

### Completed now

1. **App skeleton.** ✅ `daystar/api/` now contains a FastAPI app factory
   (`create_app()`), module-level `app`, a `daystar-api` / `python -m daystar.api`
   dev entry point, CORS wiring from `API_CORS_ORIGINS`, and a shared
   DB-connection `503` exception handler.
2. **`GET /health`.** ✅ Implemented as a readiness endpoint. It injects the real
   `get_db` seam via `Depends(get_db)`, runs `SELECT 1`, returns 200 when the DB
   is reachable, and returns a clean 503 JSON body when it is not.
3. **Initial typed contract.** ✅ `/health` has a Pydantic response model, so the
   generated OpenAPI document already exposes a meaningful schema.
4. **Tests.** ✅ FastAPI `TestClient` coverage now exercises the healthy path, the
   DB-down handler, OpenAPI exposure, and an opt-in live-DB health test.
5. **DB lifecycle refactor.** ✅ **Done** (see `docs/db-layer.md` and
   `docs/plans/db_refactor/DB_REFACTOR_PLAN.md`). `core/database.py` is now a
   lazily-built connection **pool** with a `DbSession` unit of work,
   `transaction()` (commit/rollback), and a `get_db()` generator that is the
   ready-made FastAPI `Depends` injection seam. The bundler builds a day on one
   connection (`build_bundle(day, *, session=None)`); importers run through a
   `DbSession` with batched inserts and per-day commits. CLI paths unchanged; the
   golden bundle is byte-identical.

### Completed now

1. **Pydantic contract.** ✅ `daystar.api.schemas.BundleResponse` now mirrors the
   v1 bundle contract closely enough for OpenAPI/TS codegen while leaving
   per-event payloads permissive (`extra="allow"`) so API validation never drops
   bundle fields.
2. **Data routers.** ✅ `daystar/api/routers/days.py` now exposes:
   - `GET /days`
   - `GET /days/{day}/bundle`
   - `GET /days/{day}/summary`
3. **Serving strategy.** ✅ Bundles are served **on demand** from the DB via
   `build_bundle(day, session=db)`. No prebuilt-file or cache layer yet.
4. **Payload granularity.** ✅ The API currently ships the **full bundle in one
   response**, including full HR/stage series, matching the bundle contract.
5. **Error handling.** ✅ API DB handling is now narrowed: connection outages map
   to 503, while query/constraint bugs are allowed to surface as 500s.
6. **OpenAPI contract.** ✅ `/openapi.json` now exposes the bundle/day/summary
   schemas, so the future frontend can codegen TS types from a real machine
   contract instead of only the markdown docs.

### Remaining questions / later work

1. **Auth / CORS hardening.** Still localhost-first and permissive for local dev.
2. **Payload granularity revisited.** If the day view proves heavy, split summary
   or series into narrower endpoints later.
3. **Build+cache / prebuilt serving.** Only revisit if on-demand bundle builds
   ever become noticeably slow at personal scale.
4. **Frontend sprint.** React/Vite app consuming `/days`, `/days/{day}/bundle`,
   and `/days/{day}/summary`, with TS types codegen'd from OpenAPI.

## Later sprint — React/Vite frontend

Once the API is stable: a React/Vite app consuming the bundle endpoints. The day
view is already designed in `docs/bundle-contract.md` — full-day HR/HRV panels
(background + event overlays, Option C merge in the renderer, y-axis from
`summary.physiology`), event selection showing an event's own series, and the
stress lane. Day navigation off `GET /days`.

## Environment facts

- `.env` lives at the **repo root** (not `backend/`); `config.py` loads it via `load_dotenv`.
- DB connects over TCP to **`127.0.0.1:3307`** (host `localhost` would use a unix socket — don't change it back).
- `daystar_dev` is the dev DB; **`daystar_test`** is the test DB on the same docker MariaDB. `conftest.py` forces `MARIADB_DATABASE=daystar_test` so tests can't touch dev data.
- API defaults: `API_HOST=127.0.0.1`, `API_PORT=8000`, `API_CORS_ORIGINS=http://localhost:5173`.
- Data endpoints are total over valid dates: `GET /days/{day}/bundle` returns 200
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
  golden (`DAYSTAR_REGEN_GOLDEN=1`) on intentional shape changes and review the diff.
- `core/database.py` is pooled + session-scoped (see `docs/db-layer.md`). Reads
  take a `DbSession` first arg; writes go through `session.execute`/`execute_many`.
  Don't reintroduce connection-per-query. The pool is **lazy** — never build it at
  import time (the offline unit suite asserts this).
- API endpoints should inject the DB with `Depends(get_db)` so request handling
  exercises the same pooled `DbSession` path as the rest of the app. Shared
  DB-connection error handling lives in `daystar/api/errors.py`; future routers
  should reuse that convention rather than inventing per-endpoint DB fallbacks.
- The bundle golden fixture intentionally omits `generated_at` because it is
  wall-clock. API contract tests should add a fixed value before validating
  through `BundleResponse`, rather than weakening the schema or changing the
  golden snapshot.
