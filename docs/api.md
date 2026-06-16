# Daystar API

The API lives under `backend/daystar/api/` and is built as a FastAPI app factory.

## Running the dev server

From `backend/`, with the virtualenv active:

```bash
daystar-api
# or
python -m daystar.api
```

Defaults come from `daystar.config.settings`:

- `API_HOST=127.0.0.1`
- `API_PORT=8000`
- `API_CORS_ORIGINS=http://localhost:5173` (comma-separated if you need more)

`DEBUG=true` enables uvicorn reload.

## App structure

- `daystar.api.main:create_app()` builds the FastAPI app, configures logging,
  registers CORS, installs shared exception handlers, and includes routers.
- `daystar.api.main:app` is the module-level app used by uvicorn and the console
  script.
- `daystar.api.routers/` is where endpoint modules live (`health.py`, `days.py`);
  future routers should be added there and included from `main.py`.

## Endpoints

- `GET /health` - readiness check; returns 200 when the DB is reachable and 503
  when a DB connection cannot be established.
- `GET /days` - circadian-day index for navigation, with nested
  `sources.{oura,apple,stress}` presence flags.
- `GET /days/{day}/bundle` - the full v1 bundle for a valid `YYYY-MM-DD` day,
  built on demand via `build_bundle(day, session=db)`.
- `GET /days/{day}/summary` - just the derived `summary` block from that same
  on-demand bundle build.

The API currently ships the **full bundle in one response**; there is no
backend-side cached/prebuilt serving path yet.

If `{day}` is not a valid `YYYY-MM-DD`, FastAPI rejects it with a 422 before the
handler runs.

## Database dependency

Endpoints should inject the database via `Depends(get_db)` from
`daystar.core.database`.

That keeps API requests on the same pooled, request-scoped `DbSession` path used
elsewhere in the codebase and lets tests override the dependency cleanly with
FastAPI's `dependency_overrides`.

## Error handling convention

MariaDB connection failures are handled app-wide in `daystar.api.errors`:

- reachable DB -> endpoint continues normally
- `mariadb.OperationalError` / `mariadb.InterfaceError` -> HTTP 503 with `{"status":"error","database":"down","detail":"database unavailable"}`
- other MariaDB errors (for example query/constraint bugs) are **not** masked as
  readiness failures and fall through as 500s

`GET /health` is the reference example for new endpoints: it injects `get_db`,
runs a simple query, and relies on the shared exception handler for the DB-down
path. `GET /days/{day}/bundle` is the reference data endpoint: it injects the
same request-scoped DB session and passes it through to `build_bundle(...)`.
