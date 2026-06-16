"""DB integration: the pooled connection layer (core/database.py).

Exercises the real pool — connection reuse, transaction commit/rollback, and
bulk inserts — against daystar_test. These tests intentionally COMMIT, so each
cleans up after itself (the rolled-back ``db_*`` fixtures are not used here).
Auto-skips when daystar_test is unreachable.
"""

from datetime import date, datetime

import pytest

from daystar.core.database import get_connection, transaction

pytestmark = pytest.mark.db

PROBE = "test_database_probe"
DAY = date(2099, 1, 1)


def _cleanup():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM daily_hr_samples WHERE source = ?", (PROBE,))
        conn.commit()


@pytest.fixture(autouse=True)
def _clean(_db_ready):
    _cleanup()
    yield
    _cleanup()


def _probe_count():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM daily_hr_samples WHERE source = ?", (PROBE,))
        return cur.fetchone()[0]


def _row(second):
    return (DAY, datetime(2099, 1, 1, 0, 0, second), 70, PROBE)


def test_pool_reuses_connections_across_many_borrows(_db_ready):
    # Borrow/return far more times than the pool size to prove connections are
    # reused and returned cleanly rather than leaked.
    for _ in range(20):
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            assert cur.fetchone()[0] == 1


def test_transaction_commit_is_visible(_db_ready):
    with transaction() as session:
        session.execute(
            "INSERT INTO daily_hr_samples (day, sample_ts, bpm, source) VALUES (?, ?, ?, ?)",
            _row(1),
        )
    assert _probe_count() == 1


def test_transaction_rollback_on_error_leaves_nothing(_db_ready):
    with pytest.raises(RuntimeError):
        with transaction() as session:
            session.execute(
                "INSERT INTO daily_hr_samples (day, sample_ts, bpm, source) VALUES (?, ?, ?, ?)",
                _row(2),
            )
            raise RuntimeError("boom")
    assert _probe_count() == 0


def test_uncommitted_work_does_not_leak_back_to_pool(_db_ready):
    # A connection returned to the pool must be clean: write without committing,
    # let get_connection roll it back on return, then confirm nothing persisted
    # even after the connection is reused.
    with get_connection() as conn:
        conn.cursor().execute(
            "INSERT INTO daily_hr_samples (day, sample_ts, bpm, source) VALUES (?, ?, ?, ?)",
            _row(3),
        )
        # no commit
    assert _probe_count() == 0


def test_execute_many_bulk_inserts(_db_ready):
    with transaction() as session:
        n = session.execute_many(
            "INSERT INTO daily_hr_samples (day, sample_ts, bpm, source) VALUES (?, ?, ?, ?)",
            [_row(s) for s in range(10, 25)],
        )
    assert n == 15
    assert _probe_count() == 15


def test_dbsession_query_reads_committed_rows(_db_ready):
    with transaction() as session:
        session.execute(
            "INSERT INTO daily_hr_samples (day, sample_ts, bpm, source) VALUES (?, ?, ?, ?)",
            _row(30),
        )
    with transaction() as session:
        rows = session.query(
            "SELECT bpm, source FROM daily_hr_samples WHERE source = ?",
            (PROBE,),
        )
        assert len(rows) == 1
        assert rows[0]["bpm"] == 70

        one = session.query(
            "SELECT bpm FROM daily_hr_samples WHERE source = ?",
            (PROBE,),
            fetch="one",
        )
        assert one["bpm"] == 70
