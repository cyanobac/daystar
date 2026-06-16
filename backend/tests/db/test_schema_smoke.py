"""Smoke test for the schema applier + DB fixtures.

Exercises the `db_cursor` fixture chain (which applies schema.sql to
daystar_test) and confirms the per-source tables exist. Skips automatically
when no test database is reachable.
"""

import pytest

pytestmark = pytest.mark.db

EXPECTED_TABLES = {
    "sleeps",
    "sessions",
    "workouts",
    "oura_metrics",
    "apple_metrics",
    "derived_metrics",
    "daily_hr_samples",
    "stress_samples",
}


def test_expected_tables_exist(db_cursor):
    db_cursor.execute("SHOW TABLES")
    tables = {row[0] for row in db_cursor.fetchall()}
    assert EXPECTED_TABLES.issubset(tables)
