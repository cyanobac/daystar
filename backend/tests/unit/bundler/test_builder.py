from datetime import date, datetime

from daystar.bundler import builder


def _dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 2, 27, hour, minute)


def test_build_bundle_classifies_sleep_and_summarizes(monkeypatch):
    monkeypatch.setattr(
        builder.queries,
        "fetch_sleeps_for_window",
        lambda *_args: [
            {
                "period_id": "main",
                "start_ts": _dt(5, 0),
                "end_ts": _dt(12, 0),
                "sleep_duration": 6 * 60 * 60,
                "day": date(2026, 2, 27),
                "hypnogram": {"interval": 30.0, "items": [4, 2, 2], "timestamp": _dt(5, 0)},
            },
            {
                "period_id": "nap",
                "start_ts": _dt(14, 0),
                "end_ts": _dt(14, 30),
                "sleep_duration": 20 * 60,
                "day": date(2026, 2, 27),
            },
            {
                "period_id": "next",
                "start_ts": _dt(23, 30),
                "end_ts": datetime(2026, 2, 28, 6, 45),
                "sleep_duration": 7 * 60 * 60,
                "day": date(2026, 2, 28),
            },
        ],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_sessions_for_window",
        lambda *_args: [
            {
                "session_id": "s1",
                "session_type": "meditation",
                "start_ts": _dt(9, 0),
                "end_ts": _dt(9, 20),
            }
        ],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_workouts_for_window",
        lambda *_args: [
            {
                "workout_id": "w1",
                "session_type": "walking",
                "start_ts": _dt(16, 0),
                "end_ts": _dt(16, 45),
                "distance_mi": 3.25,
            }
        ],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_food_events_for_window",
        lambda *_args: [
            {
                "id": 1,
                "food_id": 1,
                "food_name": "Coffee",
                "food_type": "drink",
                "start_ts": _dt(8, 0),
                "end_ts": None,
            },
            {
                "id": 2,
                "food_id": 2,
                "food_name": "Eggs",
                "food_type": "breakfast",
                "start_ts": _dt(10, 0),
                "end_ts": None,
            },
        ],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_notes_for_window",
        lambda *_args: [{"id": 1, "ts": _dt(11, 0), "note": "test"}],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_work_sessions_for_window",
        lambda *_args: [{"id": 1, "start_ts": _dt(17, 0), "end_ts": _dt(18, 30)}],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_oura_metrics_for_day",
        lambda *_args: {"day": date(2026, 2, 27), "readiness_score": 80},
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_apple_metrics_for_day",
        lambda *_args: {"day": date(2026, 2, 27), "daily_avg_hr": 67.5},
    )
    monkeypatch.setattr(builder.queries, "fetch_derived_metrics_for_day", lambda *_args: None)
    monkeypatch.setattr(
        builder.queries,
        "fetch_daily_hr_samples_for_day",
        lambda *_args: [
            {"sample_ts": _dt(4, 5), "bpm": 60, "source": "apple_daily"},
            {"sample_ts": _dt(4, 10), "bpm": 70, "source": "apple_daily"},
        ],
    )
    monkeypatch.setattr(
        builder.queries,
        "fetch_stress_samples_for_day",
        lambda *_args: [
            {"sample_ts": _dt(14, 0), "zone": "relaxed", "source": "oura_screenshot"},
            {"sample_ts": _dt(14, 15), "zone": "engaged", "source": "oura_screenshot"},
        ],
    )

    bundle = builder.build_bundle(date(2026, 2, 27))

    assert bundle["bundle_version"] == "v1"
    assert bundle["sources"] == {"oura": True, "apple": True, "stress": True}
    assert bundle["sleep"]["primary_id"] == "main"
    assert bundle["sleep"]["nap_ids"] == ["nap"]
    assert bundle["sleep"]["carryover_ids"] == ["next"]
    assert bundle["sleep"]["all"][0]["id"] == "main"
    # Sleep stages are exposed as a series alongside hr/hrv/motion (no top-level hypnogram).
    assert "hypnogram" not in bundle["sleep"]["all"][0]
    assert bundle["sleep"]["all"][0]["series"]["stages"]["items"] == [4, 2, 2]
    assert bundle["sleep"]["all"][0]["series"]["stages"]["interval_seconds"] == 30.0
    assert bundle["sleep"]["all"][0]["series"]["stages"]["source"] == "oura_sleep"
    assert bundle["sessions"][0]["id"] == "s1"
    assert bundle["sessions"][0]["type"] == "meditation"
    assert bundle["workouts"][0]["type"] == "walking"
    assert len(bundle["meals"]) == 1
    assert len(bundle["coffee"]) == 1
    assert bundle["summary"]["sleep"]["primary_minutes"] == 360
    assert bundle["summary"]["sessions"]["count"] == 1
    assert bundle["summary"]["workouts"]["total_distance_mi"] == 3.25
    assert bundle["summary"]["physiology"]["daily_hr_sample_count"] == 2
    assert bundle["summary"]["physiology"]["hr"]["min"] == 60
    assert bundle["summary"]["physiology"]["hr"]["max"] == 70
    assert bundle["summary"]["physiology"]["hr"]["avg"] == 65.0
    assert bundle["summary"]["physiology"]["hr"]["sources"] == ["apple_daily"]
    assert "day" not in bundle["metrics"]["oura"]
    assert bundle["timeseries"]["daily_hr_samples"][0]["timestamp"] == _dt(4, 5)
    assert bundle["sources"]["stress"] is True
    assert bundle["timeseries"]["stress_samples"][0]["zone"] == "relaxed"
    assert bundle["summary"]["stress"]["sample_count"] == 2
    assert bundle["summary"]["stress"]["transition_count"] == 1
    assert bundle["summary"]["stress"]["dominant_zone"] in {"relaxed", "engaged"}
