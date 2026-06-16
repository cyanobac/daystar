"""Row-shaping in the bundle query layer (bundler/queries.py).

Verifies the JSON-decode path without a database by passing a fake DbSession
whose ``query`` returns canned rows. All four sleep series (hr/hrv/motion/stages)
are now stored as JSON ``{interval, items, timestamp}`` (motion/hypnogram used to
be raw digit strings that the decoder mangled into giant integers); they should
decode to dicts with normalized timestamps.
"""

from datetime import datetime
from types import SimpleNamespace

from daystar.bundler import queries


def _fake_session(rows):
    """A stand-in DbSession whose .query() returns ``rows``."""
    return SimpleNamespace(query=lambda *a, **k: [dict(r) for r in rows])


def test_decode_jsonish_parses_json_text_but_passes_through_objects():
    assert queries._decode_jsonish('{"interval": 5.0, "items": [1, 2]}') == {
        "interval": 5.0,
        "items": [1, 2],
    }
    assert queries._decode_jsonish({"already": "dict"}) == {"already": "dict"}
    assert queries._decode_jsonish(None) is None


def test_fetch_sleeps_decodes_all_series_including_motion_and_stages():
    # A realistic sleep row: every series is JSON text {interval, items, timestamp}.
    row = {
        "period_id": "p1",
        "start_ts": datetime(2026, 2, 26, 6, 28),
        "end_ts": datetime(2026, 2, 26, 15, 22),
        "hr_array": '{"interval": 300.0, "items": [60, 61], "timestamp": "2026-02-26T06:28:00"}',
        "hrv_array": None,
        "motion_array": '{"interval": 30.0, "items": [2, 3, 3, 1], "timestamp": "2026-02-26T06:28:00"}',
        "hypnogram": '{"interval": 30.0, "items": [4, 4, 2, 2], "timestamp": "2026-02-26T06:28:00"}',
    }

    [out] = queries.fetch_sleeps_for_window(
        _fake_session([row]), datetime(2026, 2, 26, 4, 0), datetime(2026, 2, 27, 4, 0)
    )

    # The old regression is gone: motion is a decoded series, not a giant int.
    assert isinstance(out["motion_array"], dict)
    assert out["motion_array"]["items"] == [2, 3, 3, 1]
    assert isinstance(out["motion_array"]["timestamp"], datetime)  # normalized to naive local
    assert isinstance(out["hypnogram"], dict)
    assert out["hypnogram"]["items"] == [4, 4, 2, 2]
    assert out["hr_array"]["items"] == [60, 61]


def test_fetch_sessions_still_decodes_json_motion():
    row = {
        "session_id": "s1",
        "start_ts": datetime(2026, 2, 26, 14, 52),
        "end_ts": datetime(2026, 2, 26, 15, 22),
        "hr_array": None,
        "hrv_array": None,
        "motion_array": '{"interval": 5.0, "items": [0, 49, 47]}',
    }

    [out] = queries.fetch_sessions_for_window(
        _fake_session([row]), datetime(2026, 2, 26, 4, 0), datetime(2026, 2, 27, 4, 0)
    )

    assert isinstance(out["motion_array"], dict)
    assert out["motion_array"]["items"] == [0, 49, 47]
