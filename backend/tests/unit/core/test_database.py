"""Offline unit tests for the DB layer primitives (core/database.py).

These run with no database: importing the module must not build a pool or
connect, and the session/transaction logic is exercised against a fake
connection. The real pooled behavior is covered by ``tests/db/test_database.py``.
"""

from contextlib import contextmanager

import pytest

import daystar.core.database as database
from daystar.core.database import DbSession


def test_import_does_not_create_pool():
    # Importing this module (here and transitively via the bundler) must never
    # open a DB connection — the offline suite depends on it.
    assert database._pool is None


# --- Fakes -----------------------------------------------------------------


class FakeCursor:
    def __init__(self, conn, *, dictionary=False):
        self.conn = conn
        self.dictionary = dictionary
        self.rowcount = 0
        self._result = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        self.rowcount = 1
        self._result = [{"ok": 1}] if self.dictionary else [(1,)]

    def executemany(self, sql, seq):
        self.conn.executed.append((sql, list(seq)))
        self.rowcount = len(list(seq)) if seq else 0

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return self._result


class FakeConn:
    def __init__(self):
        self.executed = []
        self.committed = 0
        self.rolledback = 0

    def cursor(self, *, dictionary=False):
        return FakeCursor(self, dictionary=dictionary)

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolledback += 1


@pytest.fixture
def fake_conn(monkeypatch):
    """Make get_connection() yield a FakeConn instead of touching a pool."""
    conn = FakeConn()

    @contextmanager
    def _fake_get_connection():
        try:
            yield conn
        finally:
            conn.rollback()

    monkeypatch.setattr(database, "get_connection", _fake_get_connection)
    return conn


# --- DbSession -------------------------------------------------------------


def test_query_rejects_invalid_fetch_mode():
    session = DbSession(FakeConn())
    with pytest.raises(ValueError):
        session.query("SELECT 1", fetch="some")


def test_execute_many_empty_is_noop_without_cursor():
    conn = FakeConn()
    session = DbSession(conn)
    assert session.execute_many("INSERT ...", []) == 0
    assert conn.executed == []  # never opened a cursor


def test_execute_many_returns_rowcount():
    conn = FakeConn()
    session = DbSession(conn)
    assert session.execute_many("INSERT ...", [(1,), (2,), (3,)]) == 3


# --- transaction() ---------------------------------------------------------


def test_transaction_commits_on_clean_exit(fake_conn):
    with database.transaction() as session:
        session.execute("INSERT ...", (1,))
    assert fake_conn.committed == 1


def test_transaction_rolls_back_and_reraises_on_error(fake_conn):
    with pytest.raises(RuntimeError):
        with database.transaction() as session:
            session.execute("INSERT ...", (1,))
            raise RuntimeError("boom")
    assert fake_conn.committed == 0
    assert fake_conn.rolledback >= 1


# --- get_db() seam ---------------------------------------------------------


def test_get_db_yields_session_and_commits(fake_conn):
    gen = database.get_db()
    session = next(gen)
    assert isinstance(session, DbSession)
    # Closing the generator completes the transaction() context (commit).
    with pytest.raises(StopIteration):
        next(gen)
    assert fake_conn.committed == 1
