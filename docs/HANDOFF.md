# Daystar — Session Handoff

_Last updated: 2026-06-18_

The "where we left off and what's next" note. Authoritative architecture reference
is `CLAUDE.md`; the per-day payload shape is `docs/bundle-contract.md`; the
frontend is `docs/frontend.md`; local-dev setup is in `README.md`. Past session
records live in `docs/archive/`.

## Where Daystar stands

**Backend — complete ✅** (assemble → import → bundle → serve, tested + CI-gated):

- **Three decoupled sources**, each assemble → import → bundle: **Oura** (cloud:
  sleep, sessions, daily metrics/readiness), **Apple Health** (exported JSON:
  workouts, daily HR, context), **Stress** (OCR'd Oura "Daytime Stress" CSVs:
  15-min zone samples, ad-hoc `daystar-import-stress`).
- **Bundler** builds one semantic per-circadian-day JSON bundle from the DB — the
  v1 contract (`docs/bundle-contract.md`), pinned by a golden snapshot test.
- **Pooled, session-scoped DB layer** (`core/database.py`, `docs/db-layer.md`).
- **FastAPI service** (`daystar/api/`): `GET /health`, `/days`,
  `/days/{date}/bundle`, `/days/{date}/summary`; bundles built on demand; the
  bundle is an enforced `BundleResponse` contract in OpenAPI (`docs/api.md`).
- **Tests + CI**: 103 unit + 30 DB (pytest; DB opt-in via `-m db`) + a ruff gate.

**Frontend — Phase 2 UI ✅** (interactive day view) — full description in
**`docs/frontend.md`**:

- React + Vite + TypeScript + **Apache ECharts**, **TanStack Query**, **Vitest**.
  Locked to the bundle contract via TS types codegen'd from `/openapi.json`.
- A single-day timeline: **hypnogram, HR, HRV, and an events lane** on a shared
  circadian X-axis, with **full-height stress shading** and a unified crosshair
  tooltip.
- **Dark mode is the default**, with a light/dark toggle (persisted).
- **Hover an event** → its details (durations as HH:MM); the events lane is
  decoupled from the shared crosshair.
- **Click an event** → **zoom**: the chart focuses on that event's time window and
  shows only the lanes relevant to its kind (sleep → hypno/HR/HRV, meditation →
  HR/HRV, workout → HR); the day chrome hides so the chart fills the page. Esc /
  ← Back / changing day exit.
- The **view-model** (`src/viewmodel/`) is pure and unit-tested (30 tests); the
  chart/React layer is verified by build + lint.

## Next milestone — TBD

The next Phase 2/3 UI direction is still being decided. Candidate follow-ups
captured in `docs/archive/HANDOFF_2026-06-18.md` (carry-forward) and
`docs/plans/frontend/phase1_spec.md` §10: a details/overview **side panel**, a
sleep **hypnogram strip** under the day-view sleep bar, new event glyphs
(work/meals/coffee), a **CI type-drift check** on `types.gen.ts`, and
**tree-shaking ECharts**.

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

```bash
# Frontend (separate shell, from frontend/; backend must be running for the proxy)
cd frontend && npm install && npm run dev   # http://localhost:5173
npm run build && npm run lint && npm run test
npm run gen:types                           # regenerate src/api/types.gen.ts from /openapi.json
```

## Environment facts

- `.env` lives at the **repo root** (not `backend/`); `config.py` loads it via `load_dotenv`.
- DB connects over TCP to **`127.0.0.1:3307`** (host `localhost` would use a unix socket — don't change it back).
- `daystar_dev` is the dev DB; **`daystar_test`** is the test DB on the same docker MariaDB. `conftest.py` forces `MARIADB_DATABASE=daystar_test` so tests can't touch dev data.
- API defaults: `API_HOST=127.0.0.1`, `API_PORT=8000`, `API_CORS_ORIGINS=http://localhost:5173`.
- `GET /days/{date}/bundle` returns 200 for any valid day (empty days too); `/days` is the source of truth for which days have data.
- Commit attribution is disabled (`includeCoAuthoredBy: false`) — no trailers.
- Gitignored data/artifact dirs: `backend/{assemblies,bundles,workouts,stresscharts}/`.
- Canonical days: `2026-02-27` (golden bundle fixture; has a walk → workout zoom);
  `2026-02-26` (sleep + meditation, the new sleep-series format).

## Gotchas / things to remember

- Circadian day = 04:00→04:00. Sleep keyed by **wake**, sessions/workouts by
  **start**, point-samples (HR, stress) by their own time. Every event table has a
  denormalized `day DATE`.
- The bundle is the contract: keep it semantic/timestamp-based; regenerate the
  golden (`DAYSTAR_REGEN_GOLDEN=1`) on intentional shape changes and review the
  diff. `BundleResponse` must evolve in lockstep with the builder (the golden
  round-trip test enforces this).
- `core/database.py` is pooled + session-scoped (see `docs/db-layer.md`). Reads
  take a `DbSession` first arg; writes go through `session.execute`/`execute_many`.
  The pool is **lazy** — never build it at import time (the offline unit suite asserts this).
- Frontend: **ECharts can't read CSS variables**, so colors live in
  `theme/theme.ts` (handed to the chart) mirrored by a `data-theme` CSS token set.
  The view-model is theme-agnostic (returns `kind`/`zone` ids). See `docs/frontend.md`.
