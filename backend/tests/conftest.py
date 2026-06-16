"""Pytest configuration and shared fixtures.

Environment defaults are set BEFORE importing any ``daystar`` module, because
``daystar.config`` (and ``assembler.common``, which builds a ZoneInfo from
``LOCAL_TZ``) read settings at import time.
"""

import os

# --- Environment bootstrap (must run before importing daystar) -------------
# Force the test database. A stray MARIADB_DATABASE in the shell must never let
# tests — which apply schema.sql, including its DROP TABLE — touch the dev DB.
os.environ["MARIADB_DATABASE"] = "daystar_test"
os.environ.setdefault("LOCAL_TZ", "America/Phoenix")
os.environ.setdefault("DEBUG", "false")

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(*parts):
    """Read and JSON-decode a file under tests/fixtures/."""
    return json.loads(FIXTURES.joinpath(*parts).read_text())


# --- Database fixtures (opt-in: @pytest.mark.db) ---------------------------
# Imports of daystar/mariadb are deferred into the fixtures so collecting the
# offline unit suite never requires a database or driver connectivity.


@pytest.fixture(scope="session")
def _db_ready():
    """Ensure daystar_test exists with the current schema, else skip db tests."""
    import mariadb

    from daystar.config import settings
    from daystar.core.database import get_connection
    from daystar.tools.apply_schema import DEFAULT_SCHEMA_PATH, split_statements

    # Defense in depth: schema.sql contains DROP TABLE — never run it elsewhere.
    assert settings.MARIADB_DATABASE.endswith("_test"), "refusing to touch a non-test database"

    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            for statement in split_statements(Path(DEFAULT_SCHEMA_PATH).read_text()):
                cursor.execute(statement)
            conn.commit()
    except mariadb.Error as exc:
        pytest.skip(f"daystar_test database not available: {exc}")
    return True


@pytest.fixture
def db_conn(_db_ready):
    """A connection whose changes are rolled back after each test."""
    from daystar.core.database import get_connection

    with get_connection() as conn:
        conn.autocommit = False
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.fixture
def db_cursor(db_conn):
    return db_conn.cursor()


@pytest.fixture
def db_session(db_conn):
    """A DbSession over the rolled-back ``db_conn`` connection.

    Writes through this session are visible to ``db_cursor`` reads within the
    same test (same underlying connection) and roll back together at teardown.
    """
    from daystar.core.database import DbSession

    return DbSession(db_conn)
