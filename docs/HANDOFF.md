# Daystar — Session Handoff

_Last updated: 2026-06-15_

Running log to resume the Nightstar→Daystar rebuild between sessions. The
authoritative architecture reference is `CLAUDE.md`; this file is the "where we
left off and what's next" note.

## Status

Phases 1–5 complete; Phase 6 (tests + CI) started. Both Oura and Apple
pipelines are decoupled and verified end-to-end against the dev DB with real
data. The codebase is the `daystar` package under `backend/`.

### Commits this rebuild (newest first)
- `b303526` Phase 6 starter — pytest scaffold + CI; made schema.sql database-agnostic
- `ff1036c` Phase 5 — pruned dead Nightstar relic modules/functions
- `93fa58a` Phase 4B — decoupled Oura/Apple into per-source pipelines
- `e6ba9aa` Phase 4A — split daily_metrics into per-source tables; schema applier
- `70f0a74` Phase 3 — print() → logging
- `0ddca9c` DB host + assembler path fixes
- `1a8c611` Phases 1 & 2 — packaging + P0 bug fixes

## How to run (from `backend/`, venv active)

```bash
docker compose up -d                              # MariaDB on host port 3307
python -m daystar.assembler.oura --force <DAY>    # -> assemblies/oura/
python -m daystar.importer.oura  --force <DAY>    # -> DB (sleeps, sessions, oura_metrics)
python -m daystar.assembler.apple --force <DAY>   # -> assemblies/apple/ (needs files in workouts/)
python -m daystar.importer.apple  --force <DAY>   # -> DB (workouts, apple_metrics, daily_hr_samples)
python -m daystar.tools.apply_schema              # apply schema.sql to the configured DB
pytest                                            # offline unit tests
pytest -m db                                      # DB tests (need daystar_test; auto-skip otherwise)
```

## Environment facts

- `.env` lives at the **repo root** (not `backend/`); `config.py` finds it via `load_dotenv`.
- DB connects over TCP to **`127.0.0.1:3307`** (host `localhost` would use a unix socket — don't change it back).
- `daystar_dev` is the dev DB; **`daystar_test`** is provisioned on the same docker MariaDB for DB tests (daystar_user granted). `conftest.py` forces `MARIADB_DATABASE=daystar_test` so tests can't touch dev data.
- Commit attribution is disabled (`includeCoAuthoredBy: false` in user settings) — keep commits free of Co-Authored-By / "Generated with" trailers.
- A real Apple export exists at `backend/workouts/workouts_2025-03-25.json` (and other 2025 days) for exercising the Apple pipeline.

## What's next (prioritized)

1. **Grow the test suite** (the scaffold is ready; `db_cursor` fixture rolls back):
   - `common.to_naive_local` / `normalize_daily_hr_block` (timestamp + HR-sample circadian bucketing).
   - `metrics_helpers` per-source builders and `import_oura_metrics` / `import_apple_metrics` upsert idempotency (use `db_cursor`).
   - Capture a golden Oura API response + the Apple `workouts_2025-03-25.json` into `tests/fixtures/` to back assembler-level tests.
   - Consider adding a linter/formatter (ruff) — none configured yet.
2. **Phase 7 — API groundwork** before the React/Vite frontend: FastAPI + Pydantic contract, a repository/query layer, and a pooled/request-scoped DB connection to replace the connection-per-query in `core/database.py`. The current tests are what will make that connection-layer refactor safe; add a real injection seam there (today the only test seam is env vars).
3. **Deferred — `derived_metrics` second pass**: compute z-scores + 7-day rolling mean/std across `oura_metrics` + `apple_metrics` into the (currently empty) `derived_metrics` table. Aspirational; revisit once there's more data and the frontend is up. Open questions: handling windows with missing days; whether it's a third "compute" step run after both imports.

## Gotchas / things to remember

- `schema.sql` is now **database-agnostic** (no `CREATE DATABASE`/`USE`) — the connection selects the DB. Don't reintroduce a hardcoded `USE`.
- Circadian day = 04:00→04:00. Sleep keyed by **wake** time, sessions/workouts by **start** time (`core/circadian.py`). Every event table has a denormalized `day DATE`.
- `fetch_sleep`/`fetch_sessions` results dicts span `start … end+1` (crossover day); keep guards and dict init in sync (Phase 2 off-by-one, now covered by a test).
- First GitHub Actions run: confirm the MariaDB **service container comes up healthy** and the `db` job's env creds match what `conftest` expects.
