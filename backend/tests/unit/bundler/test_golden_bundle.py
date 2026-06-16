"""Golden snapshot of a full v1 bundle (the frontend contract).

Hand-authored input rows covering every source and event type are fed through
the real builder (queries monkeypatched), and the serialized result is compared
to a committed golden file. This pins the entire raw-rows -> bundle transform
(normalize + sleep classification + summary) so any unintended contract change
fails loudly. The golden file also doubles as a complete, readable example of
the shape documented in docs/bundle-contract.md.

Regenerate after an intentional contract change:
    DAYSTAR_REGEN_GOLDEN=1 pytest tests/unit/bundler/test_golden_bundle.py
then review the diff to backend/tests/fixtures/bundle/golden_bundle_2026-02-27.json.
"""

import json
import os
from datetime import date, datetime
from pathlib import Path

from daystar.assembler.common import serialize_for_json
from daystar.bundler import builder

DAY = date(2026, 2, 27)
GOLDEN_PATH = (
    Path(__file__).resolve().parents[2] / "fixtures" / "bundle" / "golden_bundle_2026-02-27.json"
)


def _dt(hour, minute=0, *, day=27):
    return datetime(2026, 2, day, hour, minute)


def _series(interval, items, start):
    # As returned by queries._normalize_rows: decoded dict, datetime timestamp.
    return {"interval": interval, "items": items, "timestamp": start}


# --- Input rows (shape the queries.* functions return) ---------------------

SLEEPS = [
    {
        "period_id": "primary",
        "day": DAY,
        "source": "oura",
        "session_type": "long_sleep",
        "start_ts": _dt(23, 50, day=26),
        "end_ts": _dt(7, 30),
        "in_bed_duration": 28800,
        "sleep_duration": 26000,
        "light_duration": 15000,
        "deep_duration": 3600,
        "rem_duration": 6000,
        "awake_duration": 1200,
        "efficiency": 88,
        "avg_hr": 56,
        "avg_hrv": 42,
        "lowest_hr": 50,
        "restless_periods": 3,
        "hr_array": _series(300.0, [55, 54, None, 57], _dt(23, 50, day=26)),
        "hrv_array": _series(300.0, [40, 45, 42, None], _dt(23, 50, day=26)),
        "motion_array": _series(30.0, [1, 2, 1, 1], _dt(23, 50, day=26)),
        "hypnogram": _series(30.0, [4, 2, 1, 2], _dt(23, 50, day=26)),
    },
    {
        "period_id": "nap",
        "day": DAY,
        "source": "oura",
        "session_type": "late_nap",
        "start_ts": _dt(14, 0),
        "end_ts": _dt(14, 30),
        "in_bed_duration": 1800,
        "sleep_duration": 1500,
        "light_duration": 1200,
        "deep_duration": 120,
        "rem_duration": 180,
        "awake_duration": 300,
        "efficiency": 70,
        "avg_hr": 62,
        "avg_hrv": 30,
        "lowest_hr": 58,
        "restless_periods": None,
        "hr_array": None,
        "hrv_array": None,
        "motion_array": None,
        "hypnogram": None,
    },
    {
        "period_id": "carryover",
        "day": date(2026, 2, 28),
        "source": "oura",
        "session_type": "long_sleep",
        "start_ts": _dt(23, 30),
        "end_ts": _dt(6, 45, day=28),
        "in_bed_duration": 26000,
        "sleep_duration": 24000,
        "light_duration": 14000,
        "deep_duration": 3000,
        "rem_duration": 5000,
        "awake_duration": 2000,
        "efficiency": 84,
        "avg_hr": 55,
        "avg_hrv": 44,
        "lowest_hr": 49,
        "restless_periods": 2,
        "hr_array": None,
        "hrv_array": None,
        "motion_array": None,
        "hypnogram": None,
    },
]

SESSIONS = [
    {
        "session_id": "med1",
        "day": DAY,
        "session_type": "meditation",
        "start_ts": _dt(9, 0),
        "end_ts": _dt(9, 20),
        "mood": "good",
        "lowest_hr": 58,
        "avg_hr": 61,
        "avg_hrv": 48,
        "hr_array": _series(5.0, [62, 61, 60], _dt(9, 0)),
        "hrv_array": _series(5.0, [46, 48, 50], _dt(9, 0)),
        "motion_array": _series(5.0, [0, 10, 5], _dt(9, 0)),
    },
]

WORKOUTS = [
    {
        "workout_id": "walk1",
        "day": DAY,
        "session_type": "walking",
        "start_ts": _dt(16, 0),
        "end_ts": _dt(16, 45),
        "distance_mi": 2.5,
        "pace_min_per_mile": 18.0,
        "avg_hr": 105,
        "max_hr": 128,
        "hr_drift": 0.04,
        "elevation_gain": 110.0,
        "calories": 180.0,
        "cal_per_min": 4.0,
        "cal_per_mile": 72.0,
        "avg_cadence": 112,
        "avg_power": None,
        "splits_array": None,
        "hr_array": _series(150.0, [98, 110, 128], _dt(16, 0)),
    },
]

FOOD_EVENTS = [
    {
        "id": 1,
        "start_ts": _dt(8, 0),
        "end_ts": None,
        "qty": 1,
        "details": None,
        "food_id": 1,
        "food_name": "Coffee",
        "food_type": "drink",
        "qualifiers": None,
        "score": None,
    },
    {
        "id": 2,
        "start_ts": _dt(8, 30),
        "end_ts": None,
        "qty": 2,
        "details": "scrambled",
        "food_id": 2,
        "food_name": "Eggs",
        "food_type": "breakfast",
        "qualifiers": None,
        "score": 3,
    },
]

NOTES = [
    {"id": 1, "ts": _dt(11, 0), "note_id": 7, "note_type": "journal", "note": "felt good"},
]

WORK_SESSIONS = [
    {
        "id": 1,
        "start_ts": _dt(13, 0),
        "end_ts": _dt(17, 0),
        "context": "deep",
        "details": "daystar",
        "type_id": 4,
        "work_type": "code",
        "work_type_description": "programming",
    },
]

OURA_METRICS = {
    "day": DAY,
    "stress_high": 1800,
    "recovery_high": 3600,
    "sr_summary": "balanced",
    "readiness_score": 82,
    "hrv_balance": 80,
    "nightly_sleep_duration": 26000,
    "nightly_efficiency": 88,
    "nightly_avg_hr": 56,
    "nightly_avg_hrv": 42,
    "nightly_respiratory_rate": 14.5,
    "fetched_at": _dt(5, 0),
    "updated_at": _dt(5, 0),
}

APPLE_METRICS = {
    "day": DAY,
    "apple_resting_hr": 54.0,
    "apple_hrv_sdnn": 45.0,
    "apple_vo2max": 41.0,
    "apple_walking_hr": 98.0,
    "apple_cardio_recovery": 22.0,
    "daily_avg_hr": 68.0,
    "daily_min_hr": 50,
    "daily_max_hr": 128,
    "daily_hr_sample_count": 4,
    "fetched_at": _dt(5, 0),
    "updated_at": _dt(5, 0),
}

DAILY_HR_SAMPLES = [
    {"day": DAY, "sample_ts": _dt(4, 5), "bpm": 58, "source": "apple_daily"},
    {"day": DAY, "sample_ts": _dt(10, 0), "bpm": 66, "source": "apple_daily"},
    {"day": DAY, "sample_ts": _dt(16, 30), "bpm": 120, "source": "apple_daily"},
    {"day": DAY, "sample_ts": _dt(22, 0), "bpm": 60, "source": "apple_daily"},
]

STRESS_SAMPLES = [
    {"day": DAY, "sample_ts": _dt(8, 0), "zone": "engaged", "source": "oura_screenshot"},
    {"day": DAY, "sample_ts": _dt(8, 15), "zone": "stressed", "source": "oura_screenshot"},
    {"day": DAY, "sample_ts": _dt(20, 0), "zone": "relaxed", "source": "oura_screenshot"},
]

QUERY_RETURNS = {
    "fetch_sleeps_for_window": SLEEPS,
    "fetch_sessions_for_window": SESSIONS,
    "fetch_workouts_for_window": WORKOUTS,
    "fetch_food_events_for_window": FOOD_EVENTS,
    "fetch_notes_for_window": NOTES,
    "fetch_work_sessions_for_window": WORK_SESSIONS,
    "fetch_oura_metrics_for_day": OURA_METRICS,
    "fetch_apple_metrics_for_day": APPLE_METRICS,
    "fetch_derived_metrics_for_day": None,
    "fetch_daily_hr_samples_for_day": DAILY_HR_SAMPLES,
    "fetch_stress_samples_for_day": STRESS_SAMPLES,
}


def test_golden_bundle(monkeypatch):
    for name, value in QUERY_RETURNS.items():
        monkeypatch.setattr(builder.queries, name, lambda *a, _v=value, **k: _v)

    bundle = serialize_for_json(builder.build_bundle(DAY))

    # generated_at is wall-clock; assert it's present, then drop it from the snapshot.
    assert bundle.pop("generated_at")

    if os.environ.get("DAYSTAR_REGEN_GOLDEN"):
        GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_PATH.write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n")

    assert GOLDEN_PATH.exists(), "golden missing; regenerate with DAYSTAR_REGEN_GOLDEN=1"
    assert bundle == json.loads(GOLDEN_PATH.read_text())
