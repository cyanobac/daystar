# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Daystar is a personal health/fitness data aggregator. It pulls sleep, meditation
sessions, and daily metrics from the **Oura** cloud API, and workouts + heart-rate
data from **Apple Health** (exported as JSON files), then normalizes everything into
a MariaDB database keyed by a custom **circadian day**.

All Python code lives in the **`daystar` package** under `backend/daystar/`
(Python 3.12), installed editable via `backend/pyproject.toml`. All imports are
absolute from the package root (`from daystar.core... import ...`). There is no
frontend yet.

## Pipeline architecture

Data flows through two distinct stages, each a runnable module with its own CLI:

1. **Assembler** (`daystar/assembler/`) — fetches from sources and writes one
   normalized JSON file per day to `backend/assemblies/day_YYYY-MM-DD.json`.
   - `main.py` orchestrates: bulk-fetches all sources, then builds a unified
     per-day payload (`sleep`, `sessions`, `workouts`, `metrics`, `readiness`,
     `context`, `daily_hr`).
   - `fetch_oura.py` → sleep, sessions, daily metrics, readiness via `oura_client.py`.
   - `fetch_apple.py` → workouts and daily HR from local Apple export JSON
     (default dir `backend/workouts/`, gitignored).
   - `common.py` → timestamp/array normalization (`to_naive_local`,
     `normalize_timeseries_array`, `serialize_for_json`).

2. **Importer** (`daystar/importer/`) — reads the assembled JSON files and upserts
   into MariaDB. `main.py` loops over a date range and calls per-table importers
   (`import_sleeps`, `import_sessions`, `import_workouts`, `import_metrics`).
   `--force` deletes existing rows before re-inserting.

Both CLIs share the same argument shape via `core/cli_helpers.py`:
`[--force] [--summary] [--dry-run] [--verbose] [START [END [PATH]]]`.
With no dates they default to today; one date means a single day; `END` is inclusive.

`daystar/core/` holds shared infrastructure: `database.py` (MariaDB connection +
`db_query`/`db_insert`/`db_execute` helpers), `circadian.py`, `db_query_event_near.py`,
and formatting/JSON utilities.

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
# Start the database (MariaDB on host port 3307)
docker compose up -d

# Python env + editable install (run from backend/)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Stage 1: fetch + assemble JSON (run from backend/, venv active)
python -m daystar.assembler.main                      # today
python -m daystar.assembler.main 2026-02-14           # single day
python -m daystar.assembler.main --summary 2025-10-01 2025-10-31
python -m daystar.assembler.main --dry-run --verbose 2026-02-10 2026-02-13

# Stage 2: import assembled JSON into the DB
python -m daystar.importer.main --force 2026-02-14
```

Dependencies and console-script entry points (`daystar-assemble`, `daystar-import`,
`daystar-apply-schema`) are declared in `backend/pyproject.toml`; `requirements.txt`
is a legacy pinned freeze. There is currently **no test suite, linter, or
formatter** configured.

## Conventions & gotchas

- **Imports are absolute from the package root**: `from daystar.core... import ...`,
  `from daystar.config import settings`. Always run as a module
  (`python -m daystar.<pkg>.main`) from `backend/` with the venv active. Don't add
  `sys.path` hacks or bare `from core...` imports.
- **Secrets** live in `.env` (loaded once by `daystar/config.py` via `settings`).
  Required keys: `MARIADB_*`, `MARIADB_PORT`, `OURA_TOKEN`, `LOCAL_TZ`, `DEBUG`.
  Copy `.env.example` to start. The DB listens on **3307** on the host.
- **Schema is the source of truth, not migrated**: `database/schema.sql` holds the
  full schema with idempotent statements (`CREATE TABLE IF NOT EXISTS`, and
  transitional `DROP TABLE IF EXISTS`). Apply changes by editing this file and
  re-running it against the DB with `python -m daystar.tools.apply_schema`
  (console script `daystar-apply-schema`), which reports created/dropped tables.
  There is no versioned migration tool.
- **Per-source metrics tables**: daily metrics live in `oura_metrics` and
  `apple_metrics` (split by source), plus `derived_metrics` for the cross-source
  second-pass stats (z/mean7/std7), which is created but not yet populated. These
  replaced the old monolithic `daily_metrics` table. `daily_hr_samples` holds raw
  Apple HR samples.
- **Oura API quirks** (see `docs/api-notes/oura.md`): Oura uses its own 6 PM
  "sleep day" rule, returns naps alongside primary sleep on the same `day`, and
  treats `end_date` as effectively exclusive — code must compensate.
- **Timestamps** are stored as naive local datetimes; conversion happens in
  `daystar/assembler/common.py:to_naive_local` using `LOCAL_TZ`.
- **Logging**: library modules use `logging.getLogger(__name__)` for diagnostic
  output; the two CLI entry points call `core/logging_setup.py:configure_logging()`
  once at startup. Level is DEBUG when `--verbose` is passed or `DEBUG=true` in the
  env, else INFO; logs go to stderr. Genuine user-facing output (`--summary` /
  `--dry-run` reports, `--help`, usage/arg errors) stays as `print()` on stdout.
  The dead `daystar/core/db_query_event_near.py` still uses `print()` and is
  pending deletion (Phase 5).
