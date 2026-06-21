"""Database connection pooling, sessions, and query helpers.

This module provides a small layer over MariaDB:

- A lazily initialized **connection pool** (built on first use, never at import
  time — the offline unit suite imports this module transitively and must not
  touch a DB).
- ``get_connection()`` — borrow a pooled connection; it is returned to the pool
  clean (rolled back, then closed) on exit.
- ``DbSession`` — a unit of work over one held connection, exposing ``query`` /
  ``execute`` / ``execute_many``. It does not own the transaction boundary; the
  surrounding context manager commits.
- ``transaction()`` — one unit of work: commit on clean exit, rollback on error.
- ``get_db()`` — a framework-agnostic dependency seam that yields a ``DbSession``
  for the life of one request (usable directly as a FastAPI ``Depends`` target).
- ``db_query`` / ``db_execute`` / ``db_execute_many`` / ``db_insert`` —
  back-compat module-level helpers, each its own short transaction.
"""

import logging
import threading
from contextlib import contextmanager

import mariadb

from daystar.config import settings

logger = logging.getLogger(__name__)

# ============================================================================
# CONNECTION POOL (lazy — created on first use, not at import)
# ============================================================================

_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    """Return the process-wide connection pool, building it on first use.

    Built lazily and under a lock so importing this module never opens a DB
    connection (the offline unit suite depends on that).
    """
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = mariadb.ConnectionPool(
                    pool_name="daystar_pool",
                    pool_size=settings.MARIADB_POOL_SIZE,
                    # Do NOT use the connector's pool_reset_connection: in
                    # mariadb-connector 1.1.14 it mishandles a pending
                    # transaction on return (uncommitted rows can survive, which
                    # breaks the rolled-back test fixtures). We instead reset
                    # state ourselves with an explicit rollback in
                    # get_connection()'s finally before the connection goes back
                    # to the pool.
                    pool_reset_connection=False,
                    # Use a real host/IP, never "localhost": the MariaDB connector
                    # treats "localhost" as a request to use a unix socket
                    # (ignoring the port), but the DB is reachable only over TCP.
                    # Defaults to 127.0.0.1 (the docker-mapped port) for host-side
                    # CLIs; the api container sets MARIADB_HOST=dev-db to reach the
                    # DB over the compose network.
                    host=settings.MARIADB_HOST,
                    port=settings.MARIADB_PORT,
                    user=settings.MARIADB_USER,
                    password=settings.MARIADB_PASSWORD,
                    database=settings.MARIADB_DATABASE,
                )
                logger.debug("created connection pool size=%d", settings.MARIADB_POOL_SIZE)
    return _pool


@contextmanager
def get_connection():
    """Borrow a pooled connection; return it to the pool clean on exit.

    Usage:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(...)

    On exit the connection is rolled back (discarding anything uncommitted) and
    closed — for a pooled connection, ``close()`` returns it to the pool rather
    than tearing down the TCP socket.
    """
    conn = None
    try:
        conn = _get_pool().get_connection()
        yield conn
    except mariadb.Error as e:
        logger.error("connection failed: %s", e)
        raise
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except mariadb.Error:
                pass
            conn.close()


# ============================================================================
# SESSION (unit of work over one held connection)
# ============================================================================


class DbSession:
    """A unit of work over a single held connection.

    Exposes ``query`` / ``execute`` / ``execute_many`` that mirror the cursor
    methods. The session does not commit on its own — the surrounding
    ``transaction()`` / ``get_db()`` context manager owns the transaction
    boundary — but ``commit`` / ``rollback`` are exposed for callers (e.g. the
    importer) that need per-unit commits inside a longer-lived session.
    """

    def __init__(self, conn):
        self._conn = conn

    @property
    def connection(self):
        """The underlying DB-API connection (for cursor-level needs)."""
        return self._conn

    def query(self, sql, params=None, *, fetch="all", dictionary=True):
        """Run a SELECT and return rows (``fetch`` is "all" or "one")."""
        if fetch not in ("one", "all"):
            raise ValueError(f"invalid fetch mode {fetch!r}")
        with self._conn.cursor(dictionary=dictionary) as cur:
            cur.execute(sql, params or ())
            return cur.fetchone() if fetch == "one" else cur.fetchall()

    def execute(self, sql, params=None) -> int:
        """Run one INSERT/UPDATE/DELETE; return affected row count."""
        with self._conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.rowcount

    def execute_many(self, sql, seq_of_params) -> int:
        """Bulk-run one statement over many param tuples; return affected rows.

        A single round trip via ``executemany``. Returns 0 for an empty sequence
        without touching the cursor.
        """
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
    """One unit of work: yields a ``DbSession``.

    Commits on clean exit; rolls back and re-raises on exception.
    """
    with get_connection() as conn:
        session = DbSession(conn)
        try:
            yield session
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def get_db():
    """Dependency seam: yield a ``DbSession`` for the life of one request.

    Framework-agnostic; usable directly as a FastAPI dependency::

        def endpoint(db: DbSession = Depends(get_db)):
            ...
    """
    with transaction() as session:
        yield session


# ============================================================================
# BACK-COMPAT MODULE-LEVEL HELPERS (each its own short transaction)
# ============================================================================


def db_query(query, params=None, *, fetch="all", dictionary=True):
    """Execute a SELECT in its own short transaction and return the rows.

    Args:
        query (str): SQL SELECT statement (use ? for parameter placeholders)
        params (tuple|None): Query parameters to substitute for ? placeholders
        fetch (str): "all" for fetchall(), "one" for fetchone()
        dictionary (bool): If True, return dict rows; if False, return tuples

    Raises:
        ValueError: if ``fetch`` is not "all" or "one".
    """
    logger.debug("db_query fetch=%s dictionary=%s", fetch, dictionary)
    logger.debug("query: %s", query)
    logger.debug("params: %s", params)
    with transaction() as session:
        return session.query(query, params, fetch=fetch, dictionary=dictionary)


def db_execute(query, params=None) -> int:
    """Execute an INSERT/UPDATE/DELETE in its own transaction.

    Returns the affected row count. Rolls back and re-raises on error.
    """
    logger.debug("db_execute query: %s", query)
    logger.debug("db_execute params: %s", params)
    with transaction() as session:
        return session.execute(query, params)


def db_execute_many(query, seq_of_params) -> int:
    """Bulk-execute one statement over many param tuples in its own transaction.

    Returns the affected row count (0 for an empty sequence).
    """
    with transaction() as session:
        return session.execute_many(query, seq_of_params)


def db_insert(query, params=None):
    """Execute an INSERT in its own transaction; return the last inserted ID."""
    logger.debug("db_insert entered")
    with transaction() as session:
        with session.connection.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.lastrowid
