# Handoff — 2026-06-19

Status snapshot for the next implementor. The immediate next task is the
**Foods quick-entry UI** (`docs/plans/custom_data/foods_ui_plan.md`, approved).
This file captures where the repo is and the non-obvious things to know before
starting.

## Where we are
Recent work (all merged to `main`) brought the **Daystar Custom** sources
(food/work/notes) up to a consistent, working state and imported the historical
food/work data:

- **#3** schema cleanup: `foods`(catalog)→`food_types` (`name`→`food_name`,
  `type`→`food_type`), `meals`→`foods`, `work_types.description`→`details`,
  dropped the dead `idx_context` index.
- **#4** finished removing the dead work-session `context` field from the API/
  bundle contract.
- **#5** renamed `daily_notes`→`notes` (note body stays in `note_content`).
- **#6** hardened `apply_schema`'s statement splitter (comment/quote-aware).
- **#7** custom-table backup/restore tools + imported the Nightstar food/work
  data into the dev DB; `food_types.id` is now **AUTO_INCREMENT**.
- **#8** fixed negative food `score` reading as 255 in the bundle (signed-TINYINT
  cast).

There are **no open PRs** and `main` is green.

## Dev DB state (`daystar_dev`)
Already migrated and populated. Custom tables now match the current schema and
hold the imported data: **47 food_types, 4 work_types, 262 foods, 104
work_sessions** (no notes). **Coffee is `food_types.id = 1`** and the UI
special-cases it (coffee is split out of meals on the timeline). The data also
lives in the gitignored seed `backend/backups/custom_tables_seed.json`; reload it
with `python -m daystar.tools.restore_custom_tables backups/custom_tables_seed.json --clear`.

## Things that will bite you (read before coding)

1. **Schema is source-of-truth, NOT migrated.** `database/schema.sql` uses
   `CREATE TABLE IF NOT EXISTS`, so editing a column/table does **not** alter an
   existing DB. Every rename/type-change this month required manually dropping the
   (empty) table in the dev DB and re-running `apply_schema`. This repeatedly bit
   us because empty tables silently kept their **stale** shape (e.g. `work_types`
   still had `description`, `work_sessions` still had `context`, `daily_notes`
   still had `type`). If you change the schema, migrate `daystar_dev` by hand and
   **reset `daystar_test`** (drop all tables + re-apply) before running db tests.

2. **mariadb connector returns signed TINYINT as unsigned under the prepared/
   binary protocol** (i.e. any query with `?` params): `-1` comes back as `255`.
   Fixed for `food_types.score` via `CAST(f.score AS SIGNED)` in
   `bundler/queries.py`. Any *new* signed TINYINT read via a parameterized query
   needs the same cast. (Only `score` can go negative today.)

3. **`foods` and `work_sessions` have no `day` column** — they're windowed by
   `start_ts`. So a newly inserted food with a given `start_ts` automatically
   appears in the right circadian day's bundle; no day computation on insert.

4. **The bundle's nested food object uses keys `name`/`type`/`qualifiers`/`score`**
   (not `food_name`/`food_type`). The new `FoodTypeDTO` should mirror that.

5. **The frontend has no mutations yet** — only read queries (`useQuery`/
   `useQueries`) and a single `getJson` client helper. This feature introduces the
   first `useMutation` + `postJson`/`deleteJson`. After any endpoint change,
   regenerate `frontend/src/api/types.gen.ts` (offline:
   `python -m daystar.tools.dump_openapi` | `openapi-typescript`); CI fails on
   drift.

6. **Frontend is single-screen, no router.** Screen swaps are done by conditional
   render in `App.tsx` (see the existing zoom-mode swap) — that's the pattern for
   the Foods Entry screen.

## Environment / workflow reminders
- Run backend from `backend/` with the venv active: `source backend/.venv/bin/activate`
  (bare `python` is not on PATH otherwise). DB is MariaDB on host port **3307**,
  docker container `mariadb_daystar`, compose service `dev-db`; databases
  `daystar_dev` (dev) and `daystar_test` (tests; `conftest.py` forces it).
- Tests: `pytest -q` (offline, default) and `MARIADB_DATABASE=daystar_test
  pytest -m db -q` (db). Lint/format: `ruff check . && ruff format --check .`.
  Frontend (from `frontend/`): `npm run lint && npm run test && npm run build`,
  `npm run gen:types`.
- **Branch + PR workflow:** work on a branch, push, open a PR with `gh`, wait for
  CI green. Don't commit to `main`.

## Plan-specific decisions already made (don't re-litigate)
- Food picker = **searchable combobox** (built from scratch, no new dep).
- **Out of scope:** creating new `food_types` inline (log-only against the
  existing catalog).
- Recent list ordered by `start_ts DESC`, paged 50 at a time.
- On submit: reset food→Coffee, qty→2, details→"" but **keep date/time**; Copy
  fills food/qty/details but **resets date/time to now**.
- Add/delete must invalidate the `['bundle', ...]` query keys so the day
  timeline + chips refresh.

## Useful references
- Plan: `docs/plans/custom_data/foods_ui_plan.md`
- Bundle/API contract: `docs/bundle-contract.md`; frontend spec: `docs/frontend.md`
- DB layer: `docs/db-layer.md`; food SELECT to reuse:
  `backend/daystar/bundler/queries.py:fetch_food_events_for_window`
