# Daystar — DB Lifecycle Refactor Plan

_Status: ✅ implemented (2026-06-16). The live contract is documented in
`docs/db-layer.md`; this file is the original plan, kept for the record._

> **Implementation deviation worth noting:** the plan specified
> `pool_reset_connection=True`. In testing, mariadb-connector 1.1.14's reset
> mishandles a pending transaction on return — uncommitted rows survived and broke
> the rolled-back test fixtures. The shipped code uses
> `pool_reset_connection=False` and relies on an explicit `rollback()` in
> `get_connection()`'s `finally` to return connections clean. Everything else
> shipped as planned.

This plan replaces the connection-per-query database layer with a **lazily
initialized connection pool** and a **request-scoped session (unit of work)** that
is **injectable** (so a later FastAPI app can hand each request its own DB handle),
while keeping every existing CLI path working. It is the "DB lifecycle refactor"
called out as item 2 of the Phase 8 milestone, to be done **before** the FastAPI
app skeleton.

---

## 1. Goals

1. **Pool connections.** Stop opening a fresh TCP connection per query. A bundle
   build currently opens ~12 connections (one per `db_query` call); pool them.
2. **Request/unit-of-work scoping.** One connection per logical unit of work
   (one bundle build, one importer run, one future HTTP request), with a single
   transaction boundary (commit on success, rollback on error).
3. **A real injection seam.** A framework-agnostic `get_db()` generator yielding a
   session, usable directly as a FastAPI `Depends(...)` later, and trivially
   substitutable in tests. Today the only seam is environment variables.
4. **Keep the CLI working and the test suite green.** The Oura/Apple/stress
   importers, the bundler, and `apply_schema` keep their current behavior. The
   golden bundle snapshot must not change.

### Non-goals (explicitly deferred)

- The FastAPI app skeleton, endpoints, CORS/auth, and Pydantic models (the next
  Phase 8 items). This plan only provides the DB seam those will consume.
- A separate `repositories/` package (see Decision D2 — rejected in favor of
  threading the session through the modules that already concentrate SQL).
- Async DB access. MariaDB connector is sync; FastAPI runs sync dependencies in a
  threadpool. Keep it sync.

---

## 2. Current state (facts the implementer needs)

- `backend/daystar/core/database.py` exposes:
  - `get_connection()` — `@contextmanager` that calls `mariadb.connect(...)` fresh
    each time (host pinned to `127.0.0.1`, never `localhost` — the connector treats
    `localhost` as a unix socket and ignores the port). Closes on exit.
  - `db_query(query, params=None, *, fetch="all", dictionary=True)` — opens a
    connection, runs one SELECT, returns rows. Returns `None` on an invalid
    `fetch` mode (silent).
  - `db_insert(query, params=None)` — insert, returns `lastrowid`.
  - `db_execute(query, params=None)` — insert/update/delete, commits, returns
    `True`. **No rollback on error.**
- **Consumers (the full set — verified by grep):**
  - `bundler/queries.py` — **reads** only, via `db_query` (≈12 functions; this is
    already the bundle read layer). Real columns: sleeps use individual duration
    columns + `hr_array, hrv_array, motion_array, hypnogram` (all JSON); sessions
    use `hr_array, hrv_array, motion_array`; workouts use `splits_array, hr_array`.
  - `importer/runner.py` — opens **one** `get_connection()` for a whole run, makes
    a cursor, loops days, calls each `import_fn(cursor, day, payload, do_delete=...)`,
    and `conn.commit()`s **once per day** (per-day atomicity across all tables).
  - `importer/import_sleeps.py`, `import_sessions.py` — per-row `cursor.execute`
    `INSERT IGNORE` (un-batched); optional `DELETE ... WHERE day=?` when `do_delete`.
  - `importer/import_metrics.py` — `_upsert_row` builds an `INSERT ... ON DUPLICATE
    KEY UPDATE` from a `{col: val}` dict; `daily_hr_samples` already uses
    `cursor.executemany`.
  - `importer/stress.py` — its own `get_connection()`; `upsert_stress_samples`
    already uses `cursor.executemany` with `ON DUPLICATE KEY UPDATE` (incl.
    `day = VALUES(day)` — the last-wins-by-`sample_ts` contract). `--force` is a
    no-op here by design.
  - `tools/apply_schema.py` — its own `get_connection()`, runs DDL, commits.
  - `db_insert` and `db_execute` currently have **no production callers** — their
    signatures/return types can change freely.
- **Tests:** `tests/conftest.py` forces `MARIADB_DATABASE=daystar_test` **before**
  importing any `daystar` module, and **defers** all DB/`mariadb` imports into
  fixtures so the offline unit suite never needs a DB. Fixtures: `_db_ready`
  (session-scoped; applies `schema.sql`, skips if unreachable), `db_conn`
  (`autocommit=False`, rolled back per test), `db_cursor`. DB importer tests call
  `import_*` with `db_cursor` directly and assert via the same cursor.
- `mariadb==1.1.14` is already pinned (`backend/pyproject.toml`). The connector
  ships `mariadb.ConnectionPool`. No new dependency required.

---

## 3. Target architecture

A single new abstraction — `DbSession` — wraps one borrowed connection and exposes
`query` / `execute` / `execute_many`. Three context managers expose it at the right
scope. The legacy module-level helpers remain as thin wrappers so nothing breaks
on day one.

```
                         ┌─────────────────────────────┐
                         │  _get_pool()  (lazy, once)   │  mariadb.ConnectionPool
                         └──────────────┬──────────────┘
                                        │ borrow / return
                    ┌───────────────────▼───────────────────┐
                    │ get_connection()  @contextmanager      │  raw conn, clean on return
                    └───────────────────┬───────────────────┘
                                        │ wraps
        ┌───────────────────────────────▼───────────────────────────────┐
        │ DbSession(conn): .query() .execute() .execute_many()           │
        │                  .commit() .rollback()                         │
        └───────────────────────────────┬───────────────────────────────┘
             ┌──────────────────────────┼──────────────────────────┐
             │                          │                          │
   transaction() ctx mgr        get_db() generator         db_query/db_execute/…
   commit on success,           (FastAPI Depends seam,     (back-compat: each call
   rollback on error            yields a DbSession)        its own short transaction)
   → importer run, bundle build
```

### 3.1 `core/database.py` (target shape — illustrative, not literal)

> Corrections baked in vs. the brainstorming notes: import from `daystar.config`
> (not `backend.config`); pool is created **lazily** (never at import time — the
> offline unit suite imports this module transitively through `bundler/queries.py`
> and must not touch a DB); use `logging`, not `print`; keep the module named
> `database` (consumers import `daystar.core.database`).

```python
import logging
import threading
from contextlib import contextmanager

import mariadb

from daystar.config import settings

logger = logging.getLogger(__name__)

_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    """Build the connection pool on first use (never at import time)."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = mariadb.ConnectionPool(
                    pool_name="daystar_pool",
                    pool_size=settings.MARIADB_POOL_SIZE,
                    pool_reset_connection=True,  # clean state on return to pool
                    host="127.0.0.1",            # never "localhost" (unix socket)
                    port=settings.MARIADB_PORT,
                    user=settings.MARIADB_USER,
                    password=settings.MARIADB_PASSWORD,
                    database=settings.MARIADB_DATABASE,
                )
                logger.debug("created connection pool size=%d", settings.MARIADB_POOL_SIZE)
    return _pool


@contextmanager
def get_connection():
    """Borrow a pooled connection; return it clean (rolled back, then closed)."""
    conn = _get_pool().get_connection()
    try:
        yield conn
    finally:
        try:
            conn.rollback()  # discard anything uncommitted before returning to pool
        except mariadb.Error:
            pass
        conn.close()  # returns the connection to the pool (does not tear down TCP)


class DbSession:
    """A unit of work over one held connection. Does not own the transaction
    boundary — the surrounding context manager (transaction()/get_db) commits."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=None, *, fetch="all", dictionary=True):
        if fetch not in ("one", "all"):
            raise ValueError(f"invalid fetch mode {fetch!r}")
        with self._conn.cursor(dictionary=dictionary) as cur:
            cur.execute(sql, params or ())
            return cur.fetchone() if fetch == "one" else cur.fetchall()

    def execute(self, sql, params=None) -> int:
        with self._conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.rowcount

    def execute_many(self, sql, seq_of_params) -> int:
        if not seq_of_params:
            return 0
        with self._conn.cursor() as cur:
            cur.executemany(sql, list(seq_of_params))
            return cur.rowcount

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()


@contextmanager
def transaction():
    """One unit of work: commit on clean exit, rollback on exception."""
    with get_connection() as conn:
        session = DbSession(conn)
        try:
            yield session
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def get_db():
    """Dependency seam: yields a DbSession for the life of one request.

    Framework-agnostic; usable directly as a FastAPI dependency:
        def endpoint(db: DbSession = Depends(get_db)): ...
    """
    with transaction() as session:
        yield session
```

### 3.2 Back-compat helpers (keep the read path working unchanged at first)

Re-implement the existing module-level helpers on top of the new primitives so
`bundler/queries.py` and `apply_schema` keep working before they are threaded:

```python
def db_query(query, params=None, *, fetch="all", dictionary=True):
    with transaction() as s:
        return s.query(query, params, fetch=fetch, dictionary=dictionary)

def db_execute(query, params=None) -> int:           # was: returns True, no rollback
    with transaction() as s:
        return s.execute(query, params)

def db_execute_many(query, seq_of_params) -> int:    # new
    with transaction() as s:
        return s.execute_many(query, seq_of_params)

def db_insert(query, params=None):
    with transaction() as s:
        with s._conn.cursor() as cur:
            cur.execute(query, params or ())
            return cur.lastrowid
```

> Behavior changes (safe — no production callers): `db_query` now **raises**
> `ValueError` on a bad `fetch` mode instead of returning `None`; `db_execute`
> returns an affected-row **count** and rolls back on error instead of returning
> `True`. The bundler only uses `db_query` with valid modes, so it is unaffected.

---

## 4. Decisions & rationale (recommendations baked into the plan)

These are the design forks. Each lists the chosen option; override before
implementing if you disagree.

- **D1 — Pool implementation: use the connector's built-in `mariadb.ConnectionPool`.**
  No new dependency, lazily initialized. _Risk:_ the connector's pool has had
  rough edges with stale connections across long idle periods. Mitigations:
  `pool_reset_connection=True`, and `get_connection()` rolls back before returning
  to the pool. If staleness bites in practice (server drops idle connections),
  the fallback is a ~30-line `queue.Queue`-based pool behind the same
  `_get_pool()`/`get_connection()` API — no consumer changes. Start with built-in.

- **D2 — No separate `repositories/` package.** The brainstorming proposed
  `core/repositories/{oura,apple,stress,bundle,presence}_repo.py`. Rejected: it
  would duplicate `bundler/queries.py` (already a read repo) and the per-table
  importers (already the write layer), and its sketched schema (`durations_json`,
  `metrics_json`, `series_hr_json` blob columns) **does not match the real
  schema** (individual duration columns + `hr_array/hrv_array/motion_array/
  hypnogram`). Instead, **thread the `DbSession` through the modules that already
  own the SQL.** Cleaner, less churn, no redundant layer.

- **D3 — One connection per `build_bundle(day)`.** `build_bundle` opens its own
  read session by default, and accepts an injected session so a future HTTP
  handler can pass its request-scoped session. `build_bundles(range)` calls
  `build_bundle` per day (sequential, ≤1 connection at a time).

- **D4 — Importer write path is threaded through `DbSession` too (unified seam),
  and the per-row sleep/session inserts are batched to `execute_many`.** The
  importer already shares one connection per run with per-day commit; this swaps
  the raw cursor for a `DbSession` and the per-row loop for one batched call. Keeps
  per-day atomicity. (If you prefer minimal churn, the importer could keep its raw
  cursor and only the pool would change — but the unified seam makes the importer
  testable and consistent with the read path, and batching is a real speedup on
  Apple HR / Oura series days.)

- **D5 — `pool_size` is configurable, default 5.** Single-user app; 5 is ample for
  the CLI (≤1 concurrent) and a handful of concurrent dev HTTP requests.

---

## 5. Staged implementation

Each stage is independently committable and leaves the suite green.

### Stage 0 — Config plumbing

1. `backend/daystar/config.py`: add
   `MARIADB_POOL_SIZE = int(os.getenv("MARIADB_POOL_SIZE", "5"))` to `Config`.
2. `.env.example`: add `MARIADB_POOL_SIZE=` (document default 5 in a comment).
3. No `.env` change required for existing dev/CI (default applies).

### Stage 1 — Pooled core + session + seam (`core/database.py`)

1. Rewrite `core/database.py` to §3.1 + §3.2: lazy `_get_pool()`, pooled
   `get_connection()` (rollback-then-close on return), `DbSession`, `transaction()`,
   `get_db()`, and the back-compat `db_query/db_execute/db_execute_many/db_insert`
   wrappers.
2. Keep the `127.0.0.1` comment and the public names already imported elsewhere
   (`get_connection`, `db_query`).
3. **Do not** create the pool at import time. Verify by importing the module with
   no DB reachable (offline unit suite must still collect & pass).
4. After this stage, every existing consumer works unchanged (now pooled). Run the
   full suite (`pytest`, then `pytest -m db`) before moving on.

### Stage 2 — Thread the session through the bundler read path

1. `bundler/queries.py`: change each `fetch_*` function to take a `session:
   DbSession` as its **first** parameter and call `session.query(...)` instead of
   the module-level `db_query`. Keep the SQL and the `_normalize_rows`/
   `_decode_jsonish` post-processing exactly as-is. Drop the
   `from daystar.core.database import db_query` import.
2. `bundler/builder.py`: `build_bundle(day, *, session=None)`. Wrap the body in a
   helper that yields the injected session or opens one:
   ```python
   from contextlib import nullcontext
   from daystar.core.database import transaction
   ...
   with (nullcontext(session) if session is not None else transaction()) as s:
       ... queries.fetch_sleeps_for_window(s, day_start, day_end) ...
   ```
   Pass `s` as the new first arg to every `queries.fetch_*` call (all ~12 sites
   listed in §2). Reads don't need a commit, but routing them through
   `transaction()` is harmless and keeps one connection for the whole build.
3. `bundler/build.py`: `build_bundles` is unchanged structurally — it still calls
   `build_bundle(day)` per day; each opens its own session.
4. Result: a bundle build goes from ~12 connections to 1.

### Stage 3 — Thread the session through the importer write path + batch inserts

1. `importer/runner.py`: replace `with get_connection() as conn: cursor =
   conn.cursor()` with `with transaction() as session:` and call
   `import_fn(session, day, payload, do_delete=...)`. **Preserve per-day commit
   semantics**: keep the per-day loop, but commit per day with `session.commit()`
   after each day's import_fns succeed (so a later day failing doesn't roll back
   already-imported earlier days — matches today's behavior). Note: `transaction()`
   also commits once at the end; an explicit per-day `session.commit()` inside the
   loop preserves the current "each day independently durable" behavior. Keep the
   `--dry-run`/`--summary` branches as-is.
2. `importer/import_sleeps.py` and `import_sessions.py`: change signature to
   `(session, day, payload, do_delete=False)`. Replace the per-row
   `cursor.execute(INSERT IGNORE ...)` loop with a single
   `session.execute_many(INSERT IGNORE ..., rows)` where `rows` is the list of
   value tuples built in the existing loop. Replace the `DELETE` with
   `session.execute("DELETE FROM <table> WHERE day = ?", (day,))`. Return the row
   count (`len(rows)`) to keep the existing return contract. **Column lists stay
   exactly as today** — sleeps: `day, period_id, start_ts, end_ts,
   in_bed_duration, sleep_duration, light_duration, deep_duration, rem_duration,
   awake_duration, efficiency, avg_hr, avg_hrv, lowest_hr, session_type, hr_array,
   hrv_array, motion_array, hypnogram`; sessions: `day, session_id, session_type,
   start_ts, end_ts, lowest_hr, avg_hr, avg_hrv, mood, hr_array, hrv_array,
   motion_array`.
3. `importer/import_metrics.py`: change `import_oura_metrics` / `import_apple_metrics`
   signature to `(session, ...)`. Update `_upsert_row(session, table, row)` to call
   `session.execute(sql, tuple(row.values()))`; replace the `daily_hr_samples`
   `cursor.executemany` with `session.execute_many(...)`; replace `DELETE`s with
   `session.execute(...)`.
4. `importer/stress.py`: replace its `get_connection()` block with
   `with transaction() as session:`. Change `upsert_stress_samples(session, samples,
   source=...)` to call `session.execute_many(...)` (keep the SQL **including
   `day = VALUES(day)`** — that is part of the last-wins contract). Commit per
   file via `session.commit()` (mirrors today's per-file commit). Keep `--force`
   as a logged no-op.
5. `tools/apply_schema.py`: optional and low priority — DDL auto-commits, and it
   runs once. Leave it on `get_connection()` (now pooled) unless you want
   consistency; if changed, it must NOT use `transaction()`'s single-commit since
   it executes many DDL statements (each auto-commits anyway). Recommendation:
   leave as-is.

### Stage 4 — Tests (see §6 for specifics)

Update fixtures and DB importer tests to the new session-based signatures; add new
coverage for the pool/session primitives. Keep the golden bundle test unchanged
and passing (the refactor must be behavior-neutral).

### Stage 5 — Documentation (see §7)

Update `CLAUDE.md`, `docs/HANDOFF.md`, and `database/schema.sql` header notes; add
a short `docs/db-layer.md` describing the pool/session/seam contract.

---

## 6. Testing plan

### 6.1 Fixture changes (`tests/conftest.py`)

- Keep `_db_ready` and `db_conn` as-is (they already use `get_connection()`, which
  is now pooled; rollback-per-test isolation still holds because the importers
  under test commit nothing when driven through a rolled-back session, and
  `get_connection()` also rolls back on return).
- Add a `db_session` fixture wrapping the rolled-back connection so importer tests
  can pass a `DbSession`:
  ```python
  @pytest.fixture
  def db_session(db_conn):
      from daystar.core.database import DbSession
      return DbSession(db_conn)
  ```
  Keep `db_cursor` for raw-cursor assertions (the tests read back rows with it).
  Both fixtures share the same underlying `db_conn`, so writes via `db_session`
  are visible to `db_cursor` reads within a test, and both roll back together.

### 6.2 Update existing DB tests

- `tests/db/test_import_metrics.py`, `tests/db/test_import_stress.py`: change the
  `import_*` / `upsert_*` calls from `db_cursor` to `db_session`; keep the
  `db_cursor`-based count/readback assertions. Behavior assertions are unchanged
  (idempotent upsert, force-delete, empty-skip, HR side-write, last-wins).
- `tests/unit/bundler/test_queries.py`: these monkeypatch `queries.db_query`.
  Replace with a tiny stub session passed as the new first arg, e.g.
  `FakeSession = SimpleNamespace(query=lambda *a, **k: [dict(row)])` and call
  `queries.fetch_sleeps_for_window(FakeSession, start, end)`. Assertions on the
  decoded/normalized rows are unchanged.
- `tests/unit/bundler/test_builder.py`, `test_golden_bundle.py`, `test_runner.py`:
  confirm they still pass. If any patch `queries.*` or call `build_bundle`, update
  to the `session=None` default (which opens its own session) or patch the
  `queries.fetch_*` functions directly. The **golden bundle output must be
  byte-identical** — do not regenerate it.

### 6.3 New tests

**Unit (offline, no DB) — `tests/unit/core/test_database.py`:**
- Importing `daystar.core.database` does **not** create a pool or connect
  (assert `database._pool is None` after import).
- `DbSession.query` raises `ValueError` on an invalid `fetch` mode (use a fake
  connection whose `cursor()` returns a context-manager stub).
- `transaction()` calls `commit` on clean exit and `rollback` + re-raises on an
  exception (inject a fake connection; assert which was called).
- `get_db()` yields a `DbSession` and the underlying connection is committed/closed
  exactly once on normal completion.
- `DbSession.execute_many([])` returns `0` without touching the cursor.

**DB integration (`@pytest.mark.db`) — `tests/db/test_database.py`:**
- `get_connection()` borrows and returns a usable connection across repeated
  borrows (loop N > pool_size times to prove connections are reused, not leaked).
- `transaction()` commits a write that a fresh `get_connection()` then sees; an
  exception inside `transaction()` leaves no row.
- `DbSession.execute_many` bulk-inserts rows into a real table (e.g.
  `daily_hr_samples`) and the count matches.
- End-to-end importer-through-session: drive `import_sleeps`/`import_sessions` via
  `db_session` and assert batched `INSERT IGNORE` + `--force` delete behave as the
  per-row version did (idempotency, dedupe on `unique_sleep (day, period_id)` /
  `unique_session (day, session_id)`).

**DB integration — bundler one-connection path:** a smoke test that
`build_bundle(day, session=injected)` produces the same bundle as
`build_bundle(day)` for a seeded day (proves injection parity).

### 6.4 Commands

```bash
cd backend && source .venv/bin/activate
pytest                 # offline unit suite (must pass with no DB)
pytest -m db           # DB integration (needs daystar_test; auto-skips otherwise)
ruff check . && ruff format --check .
```

CI (`.github/workflows/ci.yml`) needs no structural change; the existing unit + db
jobs cover the new tests. Confirm the db job's MariaDB service is reachable over
TCP on the mapped port (the pool pins `127.0.0.1`).

---

## 7. Documentation to write / update

- **New: `docs/db-layer.md`** — describe the contract: lazy pool, `get_connection`
  (low level), `DbSession` (`query`/`execute`/`execute_many`), `transaction()`
  (unit of work, commit/rollback), `get_db()` (injection seam for FastAPI and
  tests), `MARIADB_POOL_SIZE`, and the "127.0.0.1 not localhost" rule. State the
  per-day-commit invariant for importers and the one-connection-per-build rule for
  the bundler.
- **`CLAUDE.md`** — update the "Conventions & gotchas" and `core/` description: the
  layer is now **pooled + session-scoped** (not connection-per-query); list
  `get_connection`, `DbSession`, `transaction`, `get_db`; note `MARIADB_POOL_SIZE`
  in the secrets/env list. Update the importer description (import fns now take a
  `DbSession`, batched inserts). Remove the old "connection-per-query" note.
- **`docs/HANDOFF.md`** — mark the DB lifecycle refactor done; the "Pooling
  approach" open question is resolved (built-in pool, lazy, `DbSession` seam);
  remove the "core/database.py is connection-per-query today" gotcha; point the
  FastAPI skeleton at `get_db` as the ready-made `Depends` seam.
- **`database/schema.sql`** — no schema change in this refactor; no edit needed
  unless you also drop the now-transitional `daily_metrics`/`daily_stress*` DROPs
  (out of scope — leave them).
- **`.env.example`** — `MARIADB_POOL_SIZE=` (added in Stage 0).

---

## 8. Risks & mitigations

- **Pool created at import time would break the offline unit suite** (it imports
  `database` transitively via `bundler/queries.py`). _Mitigation:_ lazy
  `_get_pool()`; explicit unit test asserts no pool/connection on import.
- **Stale pooled connections** after long idle. _Mitigation:_ `pool_reset_connection
  =True` + rollback-on-return; fallback to a custom `queue.Queue` pool behind the
  same API if needed (D1).
- **Test isolation regressions** if a pooled connection leaks committed state
  between tests. _Mitigation:_ importer tests drive a rolled-back `db_session`
  (commit nothing); `get_connection()` rolls back before returning to the pool;
  per-test `db_conn` rollback retained.
- **Per-day atomicity regression in the importer.** _Mitigation:_ keep an explicit
  per-day `session.commit()` inside the runner loop (Stage 3.1); add the DB test
  that a mid-range failure preserves earlier days.
- **Golden bundle drift.** _Mitigation:_ the refactor is behavior-neutral; the
  golden snapshot test must stay byte-identical — do **not** set
  `DAYSTAR_REGEN_GOLDEN`.
- **`executemany` semantics.** `INSERT IGNORE ... ON DUPLICATE KEY` already works
  with `executemany` in this environment (`stress.py` and `import_metrics.py` do it
  today), so batching sleeps/sessions is low risk.

---

## 9. Out of scope / follow-ups (for the FastAPI phase)

- **Presence queries** (`has_oura_data(day)`, `has_apple_data`, `has_stress_data`)
  for a future `GET /days` index — add as a small `bundler`/`core` query module
  when the endpoint is built, using `DbSession`.
- **FastAPI wiring** — `Depends(get_db)`; the seam is ready here.
- **Pydantic bundle models** and OpenAPI codegen.

---

## 10. Definition of done

- [ ] `core/database.py` rewritten: lazy pool, `DbSession`, `transaction()`,
      `get_db()`, back-compat helpers; no pool/connection at import.
- [ ] `MARIADB_POOL_SIZE` in `config.py` + `.env.example`.
- [ ] Bundler reads run on one connection per build; `build_bundle` accepts an
      injected session.
- [ ] Importers (Oura/Apple/stress) run through `DbSession`; sleeps/sessions use
      batched `execute_many`; per-day commit preserved.
- [ ] Fixtures + existing DB/unit tests updated; new core + DB tests added.
- [ ] `pytest`, `pytest -m db`, and `ruff check/format --check` all green.
- [ ] Golden bundle byte-identical.
- [ ] Docs updated (`db-layer.md`, `CLAUDE.md`, `HANDOFF.md`, `.env.example`).
