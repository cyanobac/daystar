"""DB integration: the stress importer's upsert (importer/stress.py).

Verifies additive, last-wins idempotency on sample_ts and the cross-circadian-day
split, writing through the rolled-back ``db_session`` fixture and reading back with
``db_cursor`` (same connection). Auto-skips without daystar_test.
"""

from datetime import date, datetime

import pytest

from daystar.importer.stress import upsert_stress_samples

pytestmark = pytest.mark.db


def _count(cursor, day):
    cursor.execute("SELECT COUNT(*) FROM stress_samples WHERE day = ?", (day,))
    return cursor.fetchone()[0]


def _zone_at(cursor, ts):
    cursor.execute("SELECT zone FROM stress_samples WHERE sample_ts = ?", (ts,))
    return cursor.fetchone()[0]


def test_upsert_inserts_and_is_idempotent(db_session, db_cursor):
    samples = [
        {"day": date(2026, 2, 19), "sample_ts": datetime(2026, 2, 19, 14, 0), "zone": "engaged"},
        {"day": date(2026, 2, 19), "sample_ts": datetime(2026, 2, 19, 14, 15), "zone": "relaxed"},
    ]
    assert upsert_stress_samples(db_session, samples) == 2
    assert _count(db_cursor, date(2026, 2, 19)) == 2

    # Re-importing the same samples upserts in place, no duplicates.
    upsert_stress_samples(db_session, samples)
    assert _count(db_cursor, date(2026, 2, 19)) == 2


def test_upsert_is_last_wins_on_zone(db_session, db_cursor):
    ts = datetime(2026, 2, 19, 22, 45)
    upsert_stress_samples(
        db_session, [{"day": date(2026, 2, 19), "sample_ts": ts, "zone": "relaxed"}]
    )
    upsert_stress_samples(
        db_session, [{"day": date(2026, 2, 19), "sample_ts": ts, "zone": "engaged"}]
    )

    assert _count(db_cursor, date(2026, 2, 19)) == 1
    assert _zone_at(db_cursor, ts) == "engaged"


def test_upsert_splits_one_batch_across_circadian_days(db_session, db_cursor):
    # The tail of a chart crosses 04:00 into the next circadian day.
    samples = [
        {"day": date(2026, 2, 19), "sample_ts": datetime(2026, 2, 20, 3, 45), "zone": "relaxed"},
        {"day": date(2026, 2, 20), "sample_ts": datetime(2026, 2, 20, 4, 0), "zone": "restored"},
        {"day": date(2026, 2, 20), "sample_ts": datetime(2026, 2, 20, 4, 15), "zone": "relaxed"},
    ]
    upsert_stress_samples(db_session, samples)

    assert _count(db_cursor, date(2026, 2, 19)) == 1
    assert _count(db_cursor, date(2026, 2, 20)) == 2


def test_upsert_additive_across_overlapping_files(db_session, db_cursor):
    # File A contributes 02-20's pre-dawn tail; File B contributes 02-20's body.
    # Re-importing A must not wipe B's contribution (no destructive day-delete).
    file_a = [
        {"day": date(2026, 2, 20), "sample_ts": datetime(2026, 2, 20, 3, 45), "zone": "relaxed"}
    ]
    file_b = [
        {"day": date(2026, 2, 20), "sample_ts": datetime(2026, 2, 20, 14, 0), "zone": "engaged"}
    ]

    upsert_stress_samples(db_session, file_a)
    upsert_stress_samples(db_session, file_b)
    assert _count(db_cursor, date(2026, 2, 20)) == 2

    upsert_stress_samples(db_session, file_a)  # re-import A
    assert _count(db_cursor, date(2026, 2, 20)) == 2


def test_upsert_empty_is_noop(db_session, db_cursor):
    assert upsert_stress_samples(db_session, []) == 0
