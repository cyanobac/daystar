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
- `daystar.api.routers/` is where future endpoint modules should live.

## Database dependency

Endpoints should inject the database via `Depends(get_db)` from
`daystar.core.database`.

That keeps API requests on the same pooled, request-scoped `DbSession` path used
elsewhere in the codebase and lets tests override the dependency cleanly with
FastAPI's `dependency_overrides`.

## Error handling convention

MariaDB connector failures are handled app-wide in `daystar.api.errors`:

- reachable DB -> endpoint continues normally
- `mariadb.Error` -> HTTP 503 with `{"status":"error","database":"down","detail":"database unavailable"}`

`GET /health` is the reference example for new endpoints: it injects `get_db`,
runs a simple query, and relies on the shared exception handler for the DB-down
path.
