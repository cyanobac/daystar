"""Row-shaping in the bundle query layer (bundler/queries.py).

Verifies the JSON-decode path without a database by patching db_query, with
particular attention to the sleep ``motion_array`` regression: it is a TEXT
per-epoch digit string and must not be coerced into an integer by the JSON
decoder (sessions/workouts store genuine JSON and should still decode).
"""

from datetime import datetime

from daystar.bundler import queries


def test_decode_jsonish_parses_json_text_but_passes_through_objects():
    assert queries._decode_jsonish('{"interval": 5.0, "items": [1, 2]}') == {"interval": 5.0, "items": [1, 2]}
    assert queries._decode_jsonish({"already": "dict"}) == {"already": "dict"}
    assert queries._decode_jsonish(None) is None


def test_fetch_sleeps_keeps_motion_string_raw(monkeypatch):
    # A realistic sleep row: hr_array is JSON text; motion_array is a TEXT
    # per-epoch digit string; hypnogram is a TEXT stage string.
    row = {
        "period_id": "p1",
        "start_ts": datetime(2026, 2, 26, 6, 28),
        "end_ts": datetime(2026, 2, 26, 15, 22),
        "hr_array": '{"interval": 300.0, "items": [60, 61], "timestamp": "2026-02-26T06:28:00"}',
        "hrv_array": None,
        "motion_array": "2332111222",
        "hypnogram": "4444222244",
    }
    monkeypatch.setattr(queries, "db_query", lambda *a, **k: [dict(row)])

    [out] = queries.fetch_sleeps_for_window(datetime(2026, 2, 26, 4, 0), datetime(2026, 2, 27, 4, 0))

    # The regression: motion stays a string, not a giant int.
    assert out["motion_array"] == "2332111222"
    assert isinstance(out["motion_array"], str)
    assert out["hypnogram"] == "4444222244"
    # Genuine JSON arrays are still decoded into dicts.
    assert isinstance(out["hr_array"], dict)
    assert out["hr_array"]["items"] == [60, 61]


def test_fetch_sessions_still_decodes_json_motion(monkeypatch):
    row = {
        "session_id": "s1",
        "start_ts": datetime(2026, 2, 26, 14, 52),
        "end_ts": datetime(2026, 2, 26, 15, 22),
        "hr_array": None,
        "hrv_array": None,
        "motion_array": '{"interval": 5.0, "items": [0, 49, 47]}',
    }
    monkeypatch.setattr(queries, "db_query", lambda *a, **k: [dict(row)])

    [out] = queries.fetch_sessions_for_window(datetime(2026, 2, 26, 4, 0), datetime(2026, 2, 27, 4, 0))

    assert isinstance(out["motion_array"], dict)
    assert out["motion_array"]["items"] == [0, 49, 47]
