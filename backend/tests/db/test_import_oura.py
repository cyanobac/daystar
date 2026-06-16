"""DB integration: Oura sleep/session importers (import_sleeps, import_sessions).

Covers the batched executemany path: insert, INSERT IGNORE dedupe on the
(day, period_id)/(day, session_id) unique keys, and --force delete-then-reinsert.
Writes through the rolled-back ``db_session`` fixture and reads back with
``db_cursor`` (same connection). Auto-skips without daystar_test.
"""

from datetime import date

import pytest

from daystar.importer.import_sessions import import_sessions
from daystar.importer.import_sleeps import import_sleeps

pytestmark = pytest.mark.db

DAY = date(2026, 2, 27)


def _sleep_count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM sleeps WHERE day = ?", (day,))
    return cursor.fetchone()[0]


def _session_count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM sessions WHERE day = ?", (day,))
    return cursor.fetchone()[0]


# --- sleeps ----------------------------------------------------------------


def test_import_sleeps_inserts_batch(db_session, db_cursor):
    payload = {
        "sleep": [
            {"period_id": "p1", "start_ts": "2026-02-26T23:00:00", "end_ts": "2026-02-27T06:00:00"},
            {"period_id": "p2", "start_ts": "2026-02-27T13:00:00", "end_ts": "2026-02-27T13:30:00"},
        ]
    }
    assert import_sleeps(db_session, DAY, payload) == 2
    assert _sleep_count(db_cursor, DAY) == 2


def test_import_sleeps_insert_ignore_dedupes_on_period_id(db_session, db_cursor):
    payload = {
        "sleep": [
            {"period_id": "p1", "start_ts": "2026-02-26T23:00:00", "end_ts": "2026-02-27T06:00:00"}
        ]
    }
    assert import_sleeps(db_session, DAY, payload) == 1
    # Re-importing the same period_id is ignored: 0 rows written, no duplicate.
    assert import_sleeps(db_session, DAY, payload) == 0
    assert _sleep_count(db_cursor, DAY) == 1


def test_import_sleeps_force_deletes_then_reinserts(db_session, db_cursor):
    first = {
        "sleep": [
            {"period_id": "p1", "start_ts": "2026-02-26T23:00:00", "end_ts": "2026-02-27T06:00:00"},
            {"period_id": "p2", "start_ts": "2026-02-27T13:00:00", "end_ts": "2026-02-27T13:30:00"},
        ]
    }
    import_sleeps(db_session, DAY, first)
    # force replaces the day's rows with just the new set.
    second = {
        "sleep": [
            {"period_id": "p3", "start_ts": "2026-02-26T22:00:00", "end_ts": "2026-02-27T05:00:00"}
        ]
    }
    import_sleeps(db_session, DAY, second, do_delete=True)

    db_cursor.execute("SELECT period_id FROM sleeps WHERE day = ?", (DAY,))
    assert [r[0] for r in db_cursor.fetchall()] == ["p3"]


def test_import_sleeps_empty_is_noop(db_session, db_cursor):
    assert import_sleeps(db_session, DAY, {}) == 0
    assert _sleep_count(db_cursor, DAY) == 0


# --- sessions --------------------------------------------------------------


def test_import_sessions_inserts_batch(db_session, db_cursor):
    payload = {
        "sessions": [
            {
                "session_id": "s1",
                "start_ts": "2026-02-27T08:00:00",
                "end_ts": "2026-02-27T08:20:00",
            },
            {
                "session_id": "s2",
                "start_ts": "2026-02-27T18:00:00",
                "end_ts": "2026-02-27T18:10:00",
            },
        ]
    }
    assert import_sessions(db_session, DAY, payload) == 2
    assert _session_count(db_cursor, DAY) == 2


def test_import_sessions_insert_ignore_dedupes_on_session_id(db_session, db_cursor):
    payload = {
        "sessions": [
            {"session_id": "s1", "start_ts": "2026-02-27T08:00:00", "end_ts": "2026-02-27T08:20:00"}
        ]
    }
    assert import_sessions(db_session, DAY, payload) == 1
    # Re-importing the same session_id is ignored: 0 rows written, no duplicate.
    assert import_sessions(db_session, DAY, payload) == 0
    assert _session_count(db_cursor, DAY) == 1


def test_import_sessions_force_deletes_then_reinserts(db_session, db_cursor):
    import_sessions(
        db_session,
        DAY,
        {
            "sessions": [
                {
                    "session_id": "s1",
                    "start_ts": "2026-02-27T08:00:00",
                    "end_ts": "2026-02-27T08:20:00",
                }
            ]
        },
    )
    import_sessions(
        db_session,
        DAY,
        {
            "sessions": [
                {
                    "session_id": "s2",
                    "start_ts": "2026-02-27T09:00:00",
                    "end_ts": "2026-02-27T09:20:00",
                }
            ]
        },
        do_delete=True,
    )
    db_cursor.execute("SELECT session_id FROM sessions WHERE day = ?", (DAY,))
    assert [r[0] for r in db_cursor.fetchall()] == ["s2"]
