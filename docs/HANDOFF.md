# Daystar — Session Handoff

_Last updated: 2026-06-15_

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
pytest                                            # offline unit tests
pytest -m db                                      # DB tests (need daystar_test; auto-skip otherwise)
ruff check . && ruff format --check .             # lint + format (CI gates on these)
```

## Next milestone — Phase 8: FastAPI infrastructure + first endpoints

**Goal:** expose the bundle contract over HTTP so a later React/Vite sprint has a
typed, stable API to build against. The bundler already produces the exact payload
the frontend needs; Phase 8 is mostly about *serving* it well (typed contract,
proper DB lifecycle) rather than inventing new data shapes.

### Scope (proposed — confirm specifics before building)

1. **App skeleton.** A FastAPI app, likely under `daystar/api/` in the same
   package (reuse `config`, `core`, `bundler`). Console entry + `uvicorn` dev
   command. A `GET /health` (DB ping) to start. Endpoints inject the DB via
   `Depends(get_db)` (already built — see `core/database.py:get_db`).
2. **DB lifecycle refactor.** ✅ **Done** (see `docs/db-layer.md` and
   `docs/plans/db_refactor/DB_REFACTOR_PLAN.md`). `core/database.py` is now a
   lazily-built connection **pool** with a `DbSession` unit of work,
   `transaction()` (commit/rollback), and a `get_db()` generator that is the
   ready-made FastAPI `Depends` injection seam. The bundler builds a day on one
   connection (`build_bundle(day, *, session=None)`); importers run through a
   `DbSession` with batched inserts and per-day commits. CLI paths unchanged; the
   golden bundle is byte-identical.
3. **Pydantic contract.** Model the bundle (and sub-objects) as Pydantic schemas
   mirroring `docs/bundle-contract.md`. This gives request/response validation and
   an **OpenAPI schema the frontend can codegen TS types from** — turning the
   markdown contract into an enforced one. Decide how strict to be initially
   (full typing vs. a permissive first pass).
4. **First endpoints** (proposed):
   - `GET /days` — index of days that have data (for navigation).
   - `GET /days/{date}/bundle` — the full per-day bundle.
   - possibly `GET /days/{date}/summary` — just the summary block (cheap dashboard
     payload), if the full bundle is too heavy for list/overview views.
5. **Tests.** FastAPI `TestClient` + the existing DB fixtures; assert the
   endpoints return the golden-contract shape (reuse `bundle-contract.md` /
   golden fixture as the oracle).

### Open questions to settle first

- **Build-on-demand vs. pre-built bundles.** Serve `build_bundle(date)` live from
  the DB per request (simple, always fresh), serve the pre-built
  `backend/bundles/*.json` files, or build + cache? The builder is cheap, so
  on-demand is the likely default — confirm.
- **Payload granularity.** Is the full bundle (with full HR/stage series) fine to
  ship per request, or do we want the series behind a separate endpoint to keep
  the day view light? (Ties into the frontend's per-event-on-demand idea.)
- ~~**Pooling approach.**~~ Resolved: built-in `mariadb.ConnectionPool` (lazy),
  `DbSession`/`transaction()` for request-scoping, `get_db()` as the seam. See
  `docs/db-layer.md`.
- **Auth / CORS.** Single-user personal app — likely no auth (or a simple token)
  and permissive CORS for the local Vite dev server. Confirm the intended deploy
  surface (localhost-only vs. exposed).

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
