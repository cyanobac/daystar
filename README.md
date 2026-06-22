# Daystar

Daystar is a personal **health & fitness data aggregator**. It pulls sleep,
meditation sessions, and daily metrics from the **Oura** cloud API; workouts and
heart-rate data from **Apple Health** (exported as JSON); and 15-minute **stress
zones** extracted from Oura app screenshots — then normalizes everything into a
MariaDB database keyed by a custom **circadian day** and serves it as a semantic
per-day JSON "bundle" over an HTTP API.

- **Three decoupled sources** — Oura (cloud), Apple Health (file export), Stress (CSV).
- **Three-stage pipeline** per source — *assemble* → *import* → *bundle*.
- **FastAPI service** that builds and serves per-day bundles on demand.
- **MariaDB** storage; the per-circadian-day JSON bundle is the stable contract
  that feeds the frontend.
- **React/Vite/TypeScript + ECharts day view** (`frontend/`) — an interactive
  timeline: navigate days and see a hypnogram, HR, HRV, an events lane, and stress
  shading on a shared circadian axis with **12-hour clock labels**, **Day Separator**
  lines at each midnight, and a day/date row; **dark mode by default**, **hover** an
  event for its details, and **click** to **zoom** into a single event. See
  [`docs/frontend.md`](docs/frontend.md).

Backend code lives in the **`daystar` package** under `backend/` (Python 3.12);
the web UI lives in `frontend/`.

## Contents

- [How it works](#how-it-works)
- [Project layout](#project-layout)
- [Prerequisites](#prerequisites)
- [Setup](#setup)
- [The data pipeline](#the-data-pipeline)
- [Running the API](#running-the-api)
- [Running the frontend](#running-the-frontend)
- [Running with Docker (one-command dev + deploy)](#running-with-docker-one-command-dev--deploy)
- [Testing](#testing)
- [Lint & format](#lint--format)
- [Database & schema](#database--schema)
- [Configuration](#configuration)
- [Key concepts & further docs](#key-concepts--further-docs)

## How it works

Data flows through three pipeline stages, then is served by an API layer. Oura
and Apple are fully decoupled — each source has its own assemble and import entry
point and its own `backend/assemblies/<source>/` directory. Run Oura daily (cheap
API) and Apple every few days (manual export).

```
  Oura API ─┐
            ├─▶ assemble ─▶ backend/assemblies/<source>/day_YYYY-MM-DD.json
 Apple JSON ┘                       │
                                    ▼
 Stress CSV ───────────────▶  import  ─▶  MariaDB  ─▶  bundle  ─▶  FastAPI
 (no assemble step)                                  (per circadian day)   /days
                                                                           /days/{date}/bundle
```

1. **Assemble** (`daystar/assembler/`) — fetch from a source and write one
   normalized JSON file per day.
2. **Import** (`daystar/importer/`) — read assembled JSON and upsert into MariaDB.
   *Stress* is the exception: its extracted CSV **is** the assembled artifact, so it
   imports directly (no assemble step).
3. **Bundle** (`daystar/bundler/`) — read the DB and build one semantic JSON
   bundle per circadian day. This is the v1 contract (see
   [`docs/bundle-contract.md`](docs/bundle-contract.md)).
4. **API** (`daystar/api/`) — a FastAPI app that builds bundles **on demand** and
   serves them over HTTP.

The **circadian day** is a 04:00→04:00 window rather than a calendar day — the
central design concept. See [ADR-0001](docs/adr/0001-circadian-day.md).

## Project layout

```
daystar/
├── backend/                 # the daystar Python package + tests
│   ├── daystar/
│   │   ├── assembler/        # stage 1: fetch + normalize -> JSON
│   │   ├── importer/         # stage 2: JSON -> MariaDB
│   │   ├── bundler/          # stage 3: MariaDB -> per-day bundle JSON
│   │   ├── api/              # FastAPI app (factory, routers, schemas)
│   │   ├── core/             # database pool, circadian, cli, paths, logging
│   │   ├── tools/            # apply_schema and other one-off utilities
│   │   └── config.py         # settings loaded from .env
│   ├── tests/                # pytest suite, mirrors the package layout
│   └── pyproject.toml        # deps, console scripts, ruff + pytest config
├── frontend/                 # React/Vite/TS + ECharts day-view UI (see docs/frontend.md)
│   └── src/                  # api/ viewmodel/ chart/ components/ hooks/ theme/
├── database/schema.sql       # the single source of truth for the DB schema
├── docs/                     # ADRs, API notes, the bundle contract, handoff
├── docker-compose.yml        # MariaDB dev database
├── CLAUDE.md                 # authoritative architecture reference
└── README.md
```

`from_nightstar/` holds reference material from the predecessor project; it is not
part of the package.

## Prerequisites

- **Python 3.12**
- **Docker** (for the MariaDB dev database) — or your own MariaDB 12.x
- **Build tooling** for the `mariadb` connector:
  ```bash
  sudo apt install python3-dev libmariadb-dev gcc
  ```
- An **Oura personal access token** (for fetching Oura data)

## Setup

```bash
# 1. Clone
git clone git@github.com:cyanobac/daystar.git
cd daystar

# 2. Configure: copy the template and fill in values (lives at the repo root)
cp .env.example .env
$EDITOR .env

# 3. Start MariaDB (host port 3307 -> container 3306)
docker compose up -d dev-db
# (or `docker compose up` to run the FULL stack in containers — see Docker below)

# 4. Create the Python env and install the package (editable, with dev extras)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 5. Apply the schema to the dev database
python -m daystar.tools.apply_schema
```

> **Note:** `.env` lives at the **repo root** (both `docker compose` and
> `daystar.config` read it). Run `docker compose` from the repo root and all
> `python -m daystar.*` / `pytest` commands from `backend/` with the venv active.

Optionally, provision the separate test database used by the DB integration tests
(see [Testing](#testing)).

## The data pipeline

Run everything from `backend/` with the venv active. Every CLI shares the same
flags: `[--force] [--summary] [--dry-run] [--verbose] [START [END [PATH]]]`. With
no dates they default to **today**; one date is a single day; `END` is inclusive.
`--force` deletes existing rows for the day before re-inserting.

```bash
# Stage 1 — fetch + assemble JSON
python -m daystar.assembler.oura                      # Oura, today
python -m daystar.assembler.oura --summary 2026-02-01 2026-02-28
python -m daystar.assembler.apple 2026-02-14          # Apple, single day

# Stage 2 — import assembled JSON into the DB (per source)
python -m daystar.importer.oura  --force 2026-02-14
python -m daystar.importer.apple --force 2026-02-14

# Stage 2 (stress) — import extracted stress CSVs (ad-hoc; idempotent upsert)
#   reads backend/stresscharts/stress_zones_YYYY-MM-DD.csv
python -m daystar.importer.stress 2026-02-19
python -m daystar.importer.stress --summary 2026-02-07 2026-02-28

# Stage 3 — build semantic per-day bundles from the DB
python -m daystar.bundler.build --summary 2026-02-27
python -m daystar.bundler.build --force 2026-02-26 2026-02-28
```

Each stage also has a console-script equivalent installed by `pip install -e`:
`daystar-assemble-oura`, `daystar-assemble-apple`, `daystar-import-oura`,
`daystar-import-apple`, `daystar-import-stress`, `daystar-build-bundle`,
`daystar-apply-schema`.

You don't have to run these by hand for normal browsing: the **day view fetches
on demand**. Opening the app lands on today and, for any day missing Oura/Apple/
Stress data, the UI calls `POST /days/{date}/ensure` to assemble+import the
missing sources in the background (`daystar.orchestrator.ensure_day_data`
composes the same assemble + import functions for one circadian day). Only Oura
is a true cloud fetch; Apple and Stress just re-import whatever local export
files exist under `backend/workouts/` and `backend/stresscharts/`.

The user-entered custom tables (food/work/notes) can be dumped and reloaded as
JSON with `daystar-backup-custom-tables` and
`daystar-restore-custom-tables <file> [--clear]` (backups land in
`backend/backups/`):

```bash
python -m daystar.tools.backup_custom_tables
python -m daystar.tools.restore_custom_tables backups/custom_tables_seed.json --clear
```

Data/artifact directories (`backend/{assemblies,bundles,workouts,stresscharts,backups}/`)
are gitignored.

## Running the API

```bash
python -m daystar.api      # FastAPI dev server (uvicorn)
# or
daystar-api                # identical console-script entry point
```

Reload is enabled when `DEBUG=true`. The server listens on `API_HOST:API_PORT`
(defaults `127.0.0.1:8000`).

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Liveness + DB readiness (200 when reachable, 503 when not). |
| `GET /days` | Index of circadian days that have data, with per-source flags. |
| `GET /days/{date}/bundle` | The full per-day bundle, built on demand from the DB. |
| `GET /days/{date}/summary` | Just the `summary` block (cheap overview payload). |
| `POST /days/{date}/ensure` | Start a background assemble+import of a day's missing sources (202; future day → 400). |
| `GET /days/{date}/ensure` | Poll that fetch job's status (`idle`/`running`/`done`/`error`). |
| `GET /food-types` | The food catalog (`food_types`), ordered for the picker. |
| `GET /foods?limit=&offset=` | Recent food events, newest first (the entry screen's list). |
| `POST /foods` | Log one food event (201; bad `food_id` → 400). |
| `PUT /foods/{id}` | Replace one food event's fields (200; 404 if absent, 400 on bad `food_id`). |
| `DELETE /foods/{id}` | Delete one food event (204; 404 if absent). |
| `GET /work-types` | The work catalog (`work_types`), ordered by item. |
| `GET /work-sessions?limit=&offset=` | Recent work sessions, newest first (the entry screen's list). |
| `GET /work-sessions/open` | The currently-open session (`end_ts` NULL), or `null` — the entry screen prefills it to complete. |
| `POST /work-sessions` | Log one work session (201; bad `type_id` → 400). |
| `PUT /work-sessions/{id}` | Replace one work session's fields (200; 404 if absent, 400 on bad `type_id`). |
| `DELETE /work-sessions/{id}` | Delete one work session (204; 404 if absent). |
| `GET /notes?limit=&offset=` | Recent notes, newest first (the entry screen's list). |
| `POST /notes` | Log one note — body + period type (201; bad `note_type`/over-length `content` → 422). |
| `PUT /notes/{id}` | Replace one note's body + fields (200; 404 if absent). |
| `DELETE /notes/{id}` | Delete one note and its owned body row (204; 404 if absent). |
| `GET /docs` · `GET /openapi.json` | Swagger UI and the OpenAPI schema. |

The bundle shape is an **enforced** contract (`daystar/api/schemas.py:BundleResponse`),
so the OpenAPI document is suitable for frontend type generation. See
[`docs/api.md`](docs/api.md) and [`docs/bundle-contract.md`](docs/bundle-contract.md).

```bash
curl -s localhost:8000/health
curl -s localhost:8000/days
curl -s localhost:8000/days/2026-02-27/bundle
```

## Running the frontend

The web day view lives in `frontend/` (React + Vite + TypeScript + ECharts) — an
interactive timeline with a hypnogram/HR/HRV/events lanes, dark mode by default,
per-event hover detail, and click-to-zoom. **+ Foods** / **+ Work** / **+ Note**
buttons on the chips row open full-screen **entry screens** — quick-entry fields
plus a paged recent list whose rows can be **Edit**ed (loads into the form,
Submit→Update), **Delete**d, or **Copy**ed. Foods/Work pick from a searchable
combobox over the relevant catalog (Foods: Date/Time/Qty/Details; Work:
Date/Start/End/type/Details, where a blank End is an open session and an end
before the start crosses midnight); Notes have no catalog — a free-text body
(≤240 chars) plus a fixed Day/Week/Month/Year period type (Date/Time/Type/Note).
Work's End **defaults blank**, so a fresh entry logs an **open** session
(clock-in); reopening the Work screen auto-loads that open session with End set
to *now*, so one **Update** completes it (clock-out). It
talks to the API through Vite's dev proxy (`/api/*`
→ `127.0.0.1:8000`), so start the backend first, then:

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

The frontend stays locked to the bundle contract via TS types generated from the
live OpenAPI document:

```bash
npm run gen:types    # regenerate src/api/types.gen.ts (backend must be running)
npm run build        # tsc -b + vite build
npm run lint         # eslint
npm run test         # vitest unit tests (view-model transforms)
```

The frontend is documented in [`docs/frontend.md`](docs/frontend.md) (the original
design plan is [`docs/plans/frontend/phase1_spec.md`](docs/plans/frontend/phase1_spec.md)).
Point the dev proxy elsewhere with `VITE_API_TARGET` if the API isn't on `:8000`.

## Running with Docker (one-command dev + deploy)

The whole stack — **db + api + frontend** — runs from compose, so you no longer
start MariaDB, the API, and Vite separately:

```bash
docker compose up            # db (3307), api (8000), Vite HMR web (5173)
```

This uses two files merged automatically: **`docker-compose.yml`** (base: `dev-db`
+ `api`) and **`docker-compose.override.yml`** (dev: bind-mounts source for live
edits, `uvicorn --reload`, and a `node` container running the Vite dev server with
HMR). Edit a `.py` or `.tsx` and it reloads — no rebuild. The api container reaches
the DB at **`dev-db:3306`** over the compose network (set via `MARIADB_HOST`); your
host-side venv CLIs keep using `127.0.0.1:3307` unchanged.

The first time this docker command is run, the database schema must be applied: 

```bash
docker compose exec api daystar-apply-schema
```

For a **production-shaped** stack — nginx serving the built SPA and reverse-proxying
`/api/*` to the API (single origin, no CORS) — use the deploy override:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
# -> http://localhost (SPA + /api proxy), restart policies, persistent data volumes
```

This is the foundation for deploying to a cloud VM (e.g. Hetzner). TLS/domain
termination (a Caddy/nginx front) is a deliberate follow-up. Dockerfiles live at
`backend/Dockerfile` and `frontend/Dockerfile` (+ `frontend/nginx.conf`).

## Testing

Tests live in `backend/tests/` (pytest). From `backend/` with the venv active:

```bash
pytest            # fast, offline unit tests (default; DB tests deselected)
pytest -m db      # DB integration tests (auto-skip if daystar_test is absent)
```

Unit tests never touch a database. DB tests are marked `@pytest.mark.db` and run
against a **separate `daystar_test` database** so they can never touch dev data
(`tests/conftest.py` forces `MARIADB_DATABASE=daystar_test`). Provision it once:

```sql
-- connect as root, e.g.:
--   docker exec -it mariadb_daystar mariadb -uroot -p
CREATE DATABASE daystar_test;
GRANT ALL PRIVILEGES ON daystar_test.* TO '<MARIADB_USER>'@'%';
FLUSH PRIVILEGES;
```

The DB fixtures apply `database/schema.sql` and roll back after each test. CI
(`.github/workflows/ci.yml`) runs lint, the unit job, and a DB job with a MariaDB
service.

## Lint & format

[`ruff`](https://docs.astral.sh/ruff/) is configured in `backend/pyproject.toml`.
From `backend/`:

```bash
ruff check .          # lint
ruff format .         # format
ruff format --check . # verify formatting (what CI gates on)
```

The formatter owns line width; `E501` is disabled in lint.

## Database & schema

The schema is the **source of truth, and is not migrated**. `database/schema.sql`
holds the full schema with idempotent statements (`CREATE TABLE IF NOT EXISTS`,
transitional `DROP TABLE IF EXISTS`). To change it, edit the file and re-apply:

```bash
python -m daystar.tools.apply_schema   # reports created/dropped tables
```

There is no versioned migration tool. `CREATE TABLE IF NOT EXISTS` won't alter
existing columns — type changes need a manual `ALTER` on existing databases.

DB access is **pooled and session-scoped** (`daystar/core/database.py`): a lazily
built connection pool, a `DbSession` unit of work, `transaction()`
(commit/rollback), and `get_db()` (the FastAPI dependency seam). See
[`docs/db-layer.md`](docs/db-layer.md). The connection uses `127.0.0.1` (never
`localhost`, which the MariaDB connector treats as a unix socket and ignores the
port).

## Configuration

All settings come from `.env` at the repo root (loaded once by
`daystar/config.py`). Copy [`.env.example`](.env.example) to start.

| Variable | Required | Default | Purpose |
|----------|:--------:|---------|---------|
| `MARIADB_ROOT_PASSWORD` | ✓ | — | MariaDB root password (docker compose). |
| `MARIADB_USER` / `MARIADB_PASSWORD` | ✓ | — | Application DB credentials. |
| `MARIADB_DATABASE` | ✓ | — | Dev database name (e.g. `daystar_dev`). |
| `MARIADB_HOST` | | `127.0.0.1` | DB host. Host-side CLIs use the default; the api container sets it to `dev-db` (compose service). |
| `MARIADB_PORT` | ✓ | `3307` | DB port (host-mapped `3307` for CLIs; the api container uses `3306` over the compose network). |
| `MARIADB_POOL_SIZE` | | `5` | Connection pool size. |
| `OURA_TOKEN` | ✓ | — | Oura personal access token. |
| `LOCAL_TZ` | ✓ | — | IANA timezone (e.g. `America/Phoenix`); timestamps are stored as naive local. |
| `DEBUG` | | `false` | DEBUG logging + uvicorn reload when `true`. |
| `API_HOST` | | `127.0.0.1` | API bind host. |
| `API_PORT` | | `8000` | API bind port. |
| `API_CORS_ORIGINS` | | `http://localhost:5173` | Comma-separated allowed CORS origins. |

## Key concepts & further docs

- **[`CLAUDE.md`](CLAUDE.md)** — authoritative architecture reference (pipeline
  internals, conventions, gotchas).
- **[ADR-0001: the circadian day](docs/adr/0001-circadian-day.md)** — why events
  bucket into a 04:00→04:00 day.
- **[`docs/bundle-contract.md`](docs/bundle-contract.md)** — the v1 per-day bundle
  shape and conventions (the API/frontend contract).
- **[`docs/db-layer.md`](docs/db-layer.md)** — the pooled, session-scoped DB layer.
- **[`docs/api.md`](docs/api.md)** — API structure, endpoints, and conventions.
- **[`docs/frontend.md`](docs/frontend.md)** — the day-view UI: layers, theming,
  and interactions (hover detail, click-to-zoom).
- **API notes** — [Oura](docs/api-notes/oura.md) (sleep-day rule, naps, exclusive
  `end_date`) and [Apple Health](docs/api-notes/apple-health.md).
- **[`docs/archive/`](docs/archive)** — dated session handoff snapshots (status +
  what's next at each point); a fresh `docs/HANDOFF.md` is added at the root when a
  session needs to hand off mid-stream.
