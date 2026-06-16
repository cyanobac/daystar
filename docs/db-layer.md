# The DB layer (`daystar/core/database.py`)

Daystar talks to MariaDB through a small, pooled, session-scoped layer. This
document describes the contract; the code is the source of truth.

## Pieces

| Name | What it is | Use it when |
| --- | --- | --- |
| `_get_pool()` | Builds the process-wide `mariadb.ConnectionPool` **lazily** on first use (never at import). | Internal — you should not call it directly. |
| `get_connection()` | `@contextmanager`. Borrows a pooled connection; on exit rolls it back (discarding anything uncommitted) and `close()`s it (returns it to the pool). | Low-level needs (DDL in `apply_schema`, raw cursor work). |
| `DbSession` | A unit of work over **one held connection**: `query()`, `execute()`, `execute_many()`, plus `commit()`/`rollback()`. Does **not** own the transaction boundary. | Passed into query/importer functions so a whole operation shares one connection. |
| `transaction()` | `@contextmanager` yielding a `DbSession`. **Commits on clean exit, rolls back on exception.** | One logical unit of work: a bundle build, an importer run. |
| `get_db()` | Generator yielding a `DbSession` for the life of one request. Framework-agnostic — usable directly as a FastAPI `Depends` target. | API endpoints (the injection seam). |
| `db_query` / `db_execute` / `db_execute_many` / `db_insert` | Module-level convenience helpers; each opens its own short `transaction()`. | One-off ad-hoc queries outside a longer unit of work. |

## Rules and invariants

- **The pool is lazy.** Importing `daystar.core.database` (directly or
  transitively, e.g. via `bundler/queries.py`) must never open a connection. The
  offline unit suite depends on this; there is a test that asserts
  `database._pool is None` after import.
- **`host="127.0.0.1"`, never `"localhost"`.** The MariaDB connector treats
  `localhost` as a request for a unix socket and ignores the port; the DB is
  reachable only over TCP on the docker-mapped port (`MARIADB_PORT`, default 3307).
- **`pool_reset_connection=False`** — we do **not** use the connector's built-in
  reset. In mariadb-connector 1.1.14 it mishandles a pending transaction on
  return (uncommitted rows can survive, which breaks rolled-back test fixtures).
  Instead `get_connection()` issues an explicit `rollback()` before returning a
  connection to the pool, which is what guarantees a clean hand-off.
- **`DbSession` never commits implicitly.** The surrounding `transaction()` /
  `get_db()` owns the commit. The importer is the one place that calls
  `session.commit()` itself — once per circadian day — so that a later day failing
  leaves earlier days durable.
- **One connection per unit of work.** A bundle build runs all ~12 reads on a
  single connection (`build_bundle` opens its own `transaction()` by default, or
  accepts an injected `session=`). An importer run holds one connection for the
  whole range.

## Configuration

- `MARIADB_POOL_SIZE` (env / `Config`, default **5**): number of pooled
  connections. Ample for the single-user CLI (≤1 concurrent) and a handful of
  concurrent dev HTTP requests.
- All other connection settings come from the same `.env` the rest of daystar
  uses (`MARIADB_PORT`, `MARIADB_USER`, `MARIADB_PASSWORD`, `MARIADB_DATABASE`).

## Patterns

Read path (bundler) — pass the session into each query:

```python
with transaction() as session:
    rows = queries.fetch_sleeps_for_window(session, day_start, day_end)
```

Write path (importer) — one connection, commit per day:

```python
with transaction() as session:
    for day, payload in days:
        import_sleeps(session, day, payload, do_delete=force)
        import_sessions(session, day, payload, do_delete=force)
        session.commit()  # each day durable independently
```

API path (future) — inject the request-scoped session:

```python
@app.get("/days/{day}/bundle")
def get_bundle(day: date, db: DbSession = Depends(get_db)):
    return build_bundle(day, session=db)
```

## Testing

- Offline unit tests (`tests/unit/core/test_database.py`) exercise `DbSession`,
  `transaction()`, and `get_db()` against a fake connection — no DB, no pool.
- DB integration tests (`tests/db/test_database.py`, marked `@pytest.mark.db`)
  exercise the real pool: connection reuse, commit/rollback visibility, clean
  return to the pool, and bulk `execute_many`.
- The `db_session` fixture (`tests/conftest.py`) wraps the rolled-back `db_conn`
  connection so importer tests can write through a `DbSession` and read back with
  `db_cursor` (same connection); everything rolls back at teardown.
