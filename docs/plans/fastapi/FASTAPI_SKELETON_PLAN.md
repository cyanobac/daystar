# Daystar — FastAPI App Skeleton + `/health` Plan

_Status: ready to implement. Self-contained — no other documents required._

This is **Phase 8, item 1**: stand up a FastAPI app under `daystar/api/`, wired to
the existing config / DB layer / bundler, exposing a single `GET /health`
endpoint (a DB readiness ping). It deliberately ships **no data endpoints** —
`/days`, `/days/{date}/bundle`, etc. are the next plan — but the structure,
dependency seam, error handling, and tests are built so those slot in without
rework.

---

## 1. Goals

1. A runnable FastAPI app (`create_app()` factory + module-level `app`) in the
   `daystar` package, reusing `config`, `core.database`, and `core.logging_setup`.
2. `GET /health` — returns app metadata and a **DB readiness** check, using the
   `get_db` injection seam built in the DB refactor. 200 when the DB is reachable,
   503 when it is not.
3. A dev-server entry point (console script + `python -m daystar.api`) running
   uvicorn with reload.
4. A Pydantic response model for `/health` — the first piece of the typed contract
   (item 3), so OpenAPI is meaningful from day one.
5. Tests via FastAPI `TestClient`, offline by default (DB dependency overridden),
   plus one opt-in `@pytest.mark.db` test against `daystar_test`.

### Non-goals (next plans)

- Data endpoints (`/days`, `/days/{date}/bundle`, `/days/{date}/summary`) and the
  full Pydantic bundle contract.
- Auth. CORS is included minimally (see Decision D4) because the dev frontend will
  need it and it is trivial, but tightening it is deferred.

---

## 2. Current state (facts the implementer needs)

- Package: all code under `backend/daystar/` (Python 3.12), absolute imports
  (`from daystar.core... import ...`), run as modules from `backend/` with the
  venv active. Subpackages: `assembler`, `importer`, `bundler`, `core`, `tools`.
- **DB seam (already built — `daystar/core/database.py`):**
  - `get_db()` — generator yielding a `DbSession` for one unit of work; commits on
    clean exit, rolls back on error. **This is the FastAPI `Depends` target.**
  - `DbSession.query(sql, params=None, *, fetch="all"|"one", dictionary=True)`.
  - `get_connection()` raises `mariadb.Error` if the DB is unreachable (the pool is
    built lazily on first use), so a DB outage surfaces as `mariadb.Error` during
    dependency resolution.
- `daystar/config.py` → `settings` (loaded once via `python-dotenv`). Has
  `MARIADB_*`, `MARIADB_PORT`, `MARIADB_POOL_SIZE`, `DEBUG`, `LOCAL_TZ`.
- `daystar/core/logging_setup.py:configure_logging(verbose=False)` — sets root
  level (DEBUG if `verbose` or `settings.DEBUG`, else INFO), logs to stderr,
  `force=True`. Library modules use `logging.getLogger(__name__)`.
- Runtime deps are **pinned exactly** in `backend/pyproject.toml`
  (`mariadb==1.1.14`, `requests==2.34.2`, `python-dotenv==1.2.2`); console scripts
  live under `[project.scripts]`. Tests: pytest with `addopts = "... -m 'not db'"`,
  `db` marker opt-in; `--import-mode=importlib`; `testpaths = ["tests"]`.
- `tests/conftest.py` forces `MARIADB_DATABASE=daystar_test` before importing
  `daystar`, and defers DB imports into fixtures so the offline suite needs no DB.
- App version: `daystar` version `0.1.0` (pyproject); read it at runtime via
  `importlib.metadata.version("daystar")`.

---

## 3. Target layout

```
backend/daystar/api/
    __init__.py          # exports create_app
    main.py              # create_app() factory + module-level `app = create_app()`
    __main__.py          # main(): uvicorn.run(...) — console script + `python -m daystar.api`
    errors.py            # mariadb.Error -> 503 exception handler (registered app-wide)
    schemas.py           # Pydantic response models (HealthResponse to start)
    routers/
        __init__.py
        health.py        # GET /health
```

`routers/` is a package now so future data endpoints are added as new modules
(`days.py`) and included with `app.include_router(...)` — no restructuring.

---

## 4. Design (illustrative sketches — match surrounding style when implementing)

### 4.1 `schemas.py`

```python
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str          # "ok"
    database: str        # "up"
    version: str         # daystar package version
```

> Pydantic v2 ships with FastAPI; no separate dependency. Keep models in
> `api/schemas.py` for now; split into `api/schemas/` when the bundle models land.

### 4.2 `routers/health.py`

```python
import logging

from fastapi import APIRouter, Depends

from daystar.api.schemas import HealthResponse
from daystar.api.version import app_version  # or inline importlib.metadata
from daystar.core.database import DbSession, get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(db: DbSession = Depends(get_db)) -> HealthResponse:
    """Liveness + DB readiness. 503 if the database is unreachable
    (mariadb.Error during get_db resolution is mapped by the app-wide handler)."""
    db.query("SELECT 1", fetch="one")
    return HealthResponse(status="ok", database="up", version=app_version())
```

> Using `Depends(get_db)` exercises the real injection seam and means a DB outage
> raises `mariadb.Error` during dependency resolution — caught by the handler in
> §4.3 and returned as a clean 503, not a 500. Tests override `get_db` to drive
> both paths (§6).

### 4.3 `errors.py`

```python
import logging

import mariadb
from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def mariadb_error_handler(request: Request, exc: mariadb.Error) -> JSONResponse:
    logger.error("database error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"status": "error", "database": "down", "detail": "database unavailable"},
    )
```

Registered in the factory via `app.add_exception_handler(mariadb.Error, ...)`.
Benefits every future endpoint, not just `/health`.

### 4.4 `main.py`

```python
import logging

import mariadb
from fastapi import FastAPI

from daystar.api.errors import mariadb_error_handler
from daystar.api.routers import health
from daystar.core.logging_setup import configure_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    configure_logging()  # honors DEBUG; logs to stderr, leaving uvicorn's own intact
    app = FastAPI(
        title="Daystar API",
        version=app_version(),
        summary="Per-circadian-day health/fitness bundles.",
    )
    app.add_exception_handler(mariadb.Error, mariadb_error_handler)
    # CORS (see Decision D4) — permissive for the local Vite dev origin.
    _configure_cors(app)
    app.include_router(health.router)
    return app


app = create_app()
```

### 4.5 `__main__.py` (dev server)

```python
import uvicorn

from daystar.config import settings


def main() -> None:
    uvicorn.run(
        "daystar.api.main:app",
        host=settings.API_HOST,      # default 127.0.0.1
        port=settings.API_PORT,      # default 8000
        reload=settings.DEBUG,
    )


if __name__ == "__main__":
    main()
```

> Use the import-string form (`"daystar.api.main:app"`) so `reload=True` works
> (uvicorn needs an import string, not the object, to reload).

---

## 5. Implementation stages

Each stage is independently committable and leaves the suite green.

### Stage 0 — Dependencies & config

1. `backend/pyproject.toml`:
   - Add to `dependencies` (exact pins, matching repo convention; use current
     stable releases at implementation time):
     `fastapi==<x>`, `uvicorn[standard]==<x>`.
   - Add to `[project.optional-dependencies].dev`: `httpx==<x>` (required by
     Starlette's `TestClient`).
   - Add console script: `daystar-api = "daystar.api.__main__:main"`.
   - `[tool.setuptools.packages.find]` already globs `daystar*`, so `daystar.api`
     and `daystar.api.routers` are picked up automatically.
2. `daystar/config.py`: add `API_HOST = os.getenv("API_HOST", "127.0.0.1")` and
   `API_PORT = int(os.getenv("API_PORT", "8000"))`; optional
   `API_CORS_ORIGINS = os.getenv("API_CORS_ORIGINS", "http://localhost:5173")`
   (comma-split in the app).
3. `.env.example`: add `API_HOST=`, `API_PORT=`, `API_CORS_ORIGINS=` with a
   comment noting the defaults.
4. `pip install -e ".[dev]"` to pull the new deps into the venv.

### Stage 1 — App skeleton + `/health`

1. Create the `daystar/api/` tree from §3/§4: `schemas.py`, `errors.py`,
   `routers/health.py`, `main.py`, `__main__.py`, `__init__.py` files.
2. App-version helper: a small `app_version()` using
   `importlib.metadata.version("daystar")` (fallback to `"0.0.0"` if the package
   metadata is missing in an odd env). Put it where §4 references it (e.g.
   `api/version.py` or inline in `main.py`/`schemas` usage — pick one and be
   consistent).
3. `_configure_cors(app)` adds `CORSMiddleware` with origins from
   `settings.API_CORS_ORIGINS` (allow methods/headers; `allow_credentials=False`
   for a token-less single-user app).
4. Smoke it manually:
   ```bash
   cd backend && source .venv/bin/activate
   daystar-api            # or: uvicorn daystar.api.main:app --reload
   curl -s localhost:8000/health        # {"status":"ok","database":"up","version":"0.1.0"}
   curl -s localhost:8000/openapi.json  # contains /health + HealthResponse schema
   ```

### Stage 2 — Tests

See §6.

### Stage 3 — Docs

See §7.

---

## 6. Testing plan

New file: `backend/tests/api/test_health.py`.

**Offline unit tests (default suite, no DB)** — use `TestClient` and FastAPI's
`app.dependency_overrides` to substitute `get_db`:

- **Happy path:** override `get_db` to yield a fake `DbSession` whose `query`
  returns `{"1": 1}` (or a stub). Assert `GET /health` → 200 and body
  `{"status": "ok", "database": "up", "version": <non-empty>}`.
- **DB-down path:** override `get_db` with a generator that raises
  `mariadb.Error(...)`. Assert `GET /health` → 503 and
  `body["database"] == "down"`. This verifies the app-wide handler.
- **OpenAPI:** assert `GET /openapi.json` → 200 and that `paths` contains
  `/health` and `components.schemas` contains `HealthResponse`.
- **Factory isolation:** build the client from a freshly `create_app()`-ed
  instance in a fixture so overrides don't leak between tests
  (`app.dependency_overrides.clear()` on teardown).

> These never touch a DB (the fake `get_db` short-circuits the pool), so they run
> in the default offline suite. Confirm with `MARIADB_PORT=1 pytest -q` staying
> green, mirroring the DB-refactor offline guarantee.

**DB integration test (`@pytest.mark.db`)** — in `tests/api/test_health.py` or a
sibling, depend on the `_db_ready` fixture and hit `/health` with the **real**
`get_db` (no override) to confirm the live pool answers `SELECT 1` and returns
200. Auto-skips when `daystar_test` is unreachable.

**Test plumbing notes:**

- `tests/api/` needs no `__init__.py` (matches `tests/unit/...` convention;
  discovery is importlib-mode).
- `TestClient` requires `httpx` (added in Stage 0).
- Reuse the existing `tests/conftest.py` env bootstrap (it already forces
  `daystar_test`).

---

## 7. Documentation

- **`CLAUDE.md`** — add a "4. **API** (`daystar/api/`)" entry to the pipeline/arch
  section (factory `create_app`, `get_db`-injected endpoints, `/health`); add
  `daystar-api` to the console-scripts list and the run commands; note the new
  `API_*` env keys in the secrets list.
- **`docs/HANDOFF.md`** — tick Phase 8 item 1 (app skeleton + `/health`) done;
  point item 4 (data endpoints) at `routers/` as the extension point; note the
  dev command.
- **`.env.example`** — `API_HOST`/`API_PORT`/`API_CORS_ORIGINS` (Stage 0).
- **New: `docs/api.md`** — short note on running the dev server, the
  `create_app` factory, the `get_db` dependency, the `mariadb.Error → 503`
  convention, and where future routers go. Recommended so the next sprint
  (data endpoints) has a home to extend.

---

## 8. Decisions & rationale (recommendations baked in)

- **D1 — App-factory pattern (`create_app()` + module-level `app`).** Enables
  per-test app instances with isolated `dependency_overrides`; uvicorn/console
  script point at `daystar.api.main:app`. Recommended.
- **D2 — `/health` semantics: 200 when DB reachable, 503 when not** (readiness,
  not bare liveness). Implemented via `Depends(get_db)` + the app-wide
  `mariadb.Error → 503` handler, which also serves every future endpoint.
- **D3 — `/health` uses the real `get_db` seam** (not a side-channel ping), so the
  skeleton actually exercises the request-scoped DB path the DB refactor built.
- **D4 — Include minimal CORS now**, origins from `API_CORS_ORIGINS` (default the
  Vite dev origin `http://localhost:5173`), `allow_credentials=False`. Cheap, and
  the frontend sprint needs it; tightening/auth deferred.
- **D5 — Pin `fastapi`/`uvicorn`/`httpx` exactly**, matching the repo's exact-pin
  convention for runtime deps. Pick the current stable versions at implementation
  time.
- **D6 — No `/health` auth or rate limiting.** Single-user, localhost-first deploy.

---

## 9. Risks & notes

- **Uvicorn vs. our logging.** `configure_logging(force=True)` reconfigures the
  root logger; uvicorn installs its own access/error loggers. Calling
  `configure_logging()` in `create_app()` is fine (our library logs go to stderr),
  but don't fight uvicorn's loggers — leave `uvicorn`/`uvicorn.access` alone.
- **Reload needs an import string.** `__main__.py` passes
  `"daystar.api.main:app"`, not the `app` object, so `reload=settings.DEBUG`
  works.
- **Lazy pool + first request.** The pool builds on the first `/health` request.
  A DB-down first request raises `mariadb.Error` → 503 (handled), and the pool is
  retried on the next request (it stays `None` until a successful build). Confirm
  a transient outage recovers without restarting the app; if the connector caches
  a half-built pool, add a guard in `_get_pool()` to reset `_pool` on build
  failure (small follow-up if observed).
- **Offline test guarantee.** The default suite must not require a DB; the fake
  `get_db` overrides ensure this. Verify with `MARIADB_PORT=1 pytest -q`.

---

## 10. Definition of done

- [ ] `fastapi`, `uvicorn[standard]` (deps) + `httpx` (dev) pinned; `daystar-api`
      console script; `API_*` config + `.env.example`.
- [ ] `daystar/api/` skeleton: `create_app()`, module `app`, `/health`,
      `HealthResponse`, `mariadb.Error → 503` handler, CORS.
- [ ] `daystar-api` (and `uvicorn daystar.api.main:app`) serve `/health` → 200 and
      a populated `/openapi.json`.
- [ ] `tests/api/test_health.py`: offline happy-path + 503 + OpenAPI tests, plus a
      `@pytest.mark.db` live-DB test; `pytest`, `pytest -m db`, and
      `MARIADB_PORT=1 pytest` all green; `ruff check/format --check` clean.
- [ ] Docs updated (`CLAUDE.md`, `HANDOFF.md`, `.env.example`, optional `docs/api.md`).

---

## 11. Out of scope / next plan

- `GET /days` (index of days with data), `GET /days/{date}/bundle` (calls
  `build_bundle(date, session=db)`), optional `GET /days/{date}/summary`.
- Full Pydantic bundle models mirroring `docs/bundle-contract.md` + TS codegen
  from OpenAPI.
- Build-on-demand vs. pre-built/cached bundle serving decision.
- Auth and CORS hardening for any non-localhost deploy.
