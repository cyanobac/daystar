"""DB integration: per-source metrics importers (importer/import_metrics.py).

Exercises upsert idempotency, --force-style deletes, the empty-row skip, and
the daily_hr_samples side-write. Writes through the rolled-back ``db_session``
fixture and reads back with ``db_cursor`` (same connection) so nothing persists;
auto-skips when daystar_test is unreachable.
"""

from datetime import date

import pytest

from daystar.importer.import_metrics import import_apple_metrics, import_oura_metrics

pytestmark = pytest.mark.db

DAY = date(2026, 2, 27)


def _oura_count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM oura_metrics WHERE day = ?", (day,))
    return cursor.fetchone()[0]


def _apple_count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM apple_metrics WHERE day = ?", (day,))
    return cursor.fetchone()[0]


def _hr_count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM daily_hr_samples WHERE day = ?", (day,))
    return cursor.fetchone()[0]


# --- Oura ------------------------------------------------------------------


def test_import_oura_metrics_inserts_then_is_idempotent(db_session, db_cursor):
    payload = {"readiness": {"readiness_score": 80}, "metrics": {"stress_high": 100}}

    assert import_oura_metrics(db_session, DAY, payload) == 1
    assert _oura_count(db_cursor, DAY) == 1

    # Re-running the same import upserts in place rather than duplicating.
    assert import_oura_metrics(db_session, DAY, payload) == 1
    assert _oura_count(db_cursor, DAY) == 1


def test_import_oura_metrics_upsert_overwrites_changed_values(db_session, db_cursor):
    import_oura_metrics(db_session, DAY, {"readiness": {"readiness_score": 80}})
    import_oura_metrics(db_session, DAY, {"readiness": {"readiness_score": 91}})

    db_cursor.execute("SELECT readiness_score FROM oura_metrics WHERE day = ?", (DAY,))
    assert db_cursor.fetchone()[0] == 91
    assert _oura_count(db_cursor, DAY) == 1


def test_import_oura_metrics_empty_payload_writes_nothing(db_session, db_cursor):
    assert import_oura_metrics(db_session, DAY, {}) == 0
    assert _oura_count(db_cursor, DAY) == 0


def test_import_oura_metrics_force_deletes_before_insert(db_session, db_cursor):
    import_oura_metrics(db_session, DAY, {"readiness": {"readiness_score": 80}})
    # do_delete with an empty payload should leave no row behind.
    assert import_oura_metrics(db_session, DAY, {}, do_delete=True) == 0
    assert _oura_count(db_cursor, DAY) == 0


# --- Apple -----------------------------------------------------------------


def test_import_apple_metrics_writes_row_and_hr_samples(db_session, db_cursor):
    payload = {
        "context": {"apple_resting_hr": 52.0},
        "daily_hr": {
            "avg_hr": 67.5,
            "sample_count": 2,
            "samples": [
                {"timestamp": "2026-02-27T09:00:00", "bpm": 70.2},
                {"timestamp": "2026-02-27T09:05:00", "bpm": 72.8},
            ],
        },
    }

    assert import_apple_metrics(db_session, DAY, payload) == 1
    assert _apple_count(db_cursor, DAY) == 1
    assert _hr_count(db_cursor, DAY) == 2

    db_cursor.execute("SELECT bpm FROM daily_hr_samples WHERE day = ? ORDER BY sample_ts", (DAY,))
    assert [r[0] for r in db_cursor.fetchall()] == [70, 73]


def test_import_apple_metrics_force_replaces_hr_samples(db_session, db_cursor):
    payload = {
        "daily_hr": {"samples": [{"timestamp": "2026-02-27T09:00:00", "bpm": 70}]},
        "context": {"apple_resting_hr": 52.0},
    }
    import_apple_metrics(db_session, DAY, payload)
    # Without do_delete the daily_hr_samples table (no upsert key) would double up.
    import_apple_metrics(db_session, DAY, payload, do_delete=True)

    assert _hr_count(db_cursor, DAY) == 1
    assert _apple_count(db_cursor, DAY) == 1


def test_import_apple_metrics_metrics_row_is_idempotent(db_session, db_cursor):
    payload = {"context": {"apple_resting_hr": 52.0}}
    import_apple_metrics(db_session, DAY, payload)
    import_apple_metrics(db_session, DAY, payload)
    assert _apple_count(db_cursor, DAY) == 1


def test_import_apple_metrics_hr_only_payload_writes_samples_without_metrics_row(
    db_session, db_cursor
):
    payload = {"daily_hr": {"samples": [{"timestamp": "2026-02-27T09:00:00", "bpm": 70}]}}
    assert import_apple_metrics(db_session, DAY, payload) == 0
    assert _apple_count(db_cursor, DAY) == 0
    assert _hr_count(db_cursor, DAY) == 1
