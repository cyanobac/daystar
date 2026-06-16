"""Summary shaping for bundles (bundler/summary.py).

Focuses on the enriched summary.sleep block: stage minutes, efficiency, and
HR/HRV pulled from the classified primary sleep.
"""

from datetime import date, datetime

from daystar.bundler.summary import (
    _sleep_stage_minutes,
    build_stress_summary,
    build_summary,
    classify_sleep_periods,
)


def _stress(zone):
    return {"zone": zone, "timestamp": None, "source": "oura_screenshot"}


def test_build_stress_summary_rolls_up_zone_minutes_and_transitions():
    samples = [_stress(z) for z in ["relaxed", "relaxed", "engaged", "engaged", "relaxed", "stressed"]]

    summary = build_stress_summary(samples)

    assert summary["sample_count"] == 6
    assert summary["coverage_minutes"] == 90
    assert summary["zone_minutes"] == {"stressed": 15, "engaged": 30, "relaxed": 45, "restored": 0}
    assert summary["dominant_zone"] == "relaxed"
    # relaxed->engaged->relaxed->stressed = 3 changes (consecutive repeats ignored).
    assert summary["transition_count"] == 3


def test_build_stress_summary_empty():
    summary = build_stress_summary([])
    assert summary["sample_count"] == 0
    assert summary["coverage_minutes"] == 0
    assert summary["dominant_zone"] is None
    assert summary["transition_count"] == 0
    assert summary["zone_minutes"] == {"stressed": 0, "engaged": 0, "relaxed": 0, "restored": 0}


def _sleep(period_id, start, end, *, sleep_seconds, **durations_and_metrics):
    durations = {
        "deep_seconds": durations_and_metrics.get("deep_seconds"),
        "rem_seconds": durations_and_metrics.get("rem_seconds"),
        "light_seconds": durations_and_metrics.get("light_seconds"),
        "awake_seconds": durations_and_metrics.get("awake_seconds"),
        "sleep_seconds": sleep_seconds,
    }
    metrics = {
        "efficiency": durations_and_metrics.get("efficiency"),
        "avg_hr": durations_and_metrics.get("avg_hr"),
        "avg_hrv": durations_and_metrics.get("avg_hrv"),
        "lowest_hr": durations_and_metrics.get("lowest_hr"),
    }
    return {"id": period_id, "start": start, "end": end, "durations": durations, "metrics": metrics}


def _bundle_with_sleeps(sleeps, day_start, day_end):
    return {
        "sources": {"oura": True, "apple": False},
        "sleep": classify_sleep_periods(sleeps, day_start, day_end),
        "sessions": [],
        "workouts": [],
        "work": [],
        "meals": [],
        "coffee": [],
        "notes": [],
        "timeseries": {"daily_hr_samples": [], "stress_samples": []},
    }


def test_sleep_stage_minutes_converts_seconds():
    sleep = _sleep(
        "x", None, None, sleep_seconds=0,
        deep_seconds=1620, rem_seconds=7380, light_seconds=25020, awake_seconds=2610,
    )
    assert _sleep_stage_minutes(sleep) == {"deep": 27, "rem": 123, "light": 417, "awake": 43}


def test_sleep_stage_minutes_tolerates_missing_durations():
    assert _sleep_stage_minutes({"durations": {}}) == {
        "deep": None,
        "rem": None,
        "light": None,
        "awake": None,
    }


def test_build_summary_surfaces_primary_sleep_architecture():
    day_start = datetime(2026, 2, 26, 4, 0)
    day_end = datetime(2026, 2, 27, 4, 0)
    primary = _sleep(
        "primary",
        datetime(2026, 2, 26, 6, 28),
        datetime(2026, 2, 26, 15, 22),
        sleep_seconds=25710,
        deep_seconds=960, rem_seconds=6120, light_seconds=18630, awake_seconds=6348,
        efficiency=80, avg_hr=66, avg_hrv=18, lowest_hr=58,
    )
    nap = _sleep(
        "nap",
        datetime(2026, 2, 26, 19, 45),
        datetime(2026, 2, 26, 22, 47),
        sleep_seconds=8310,
        efficiency=76, avg_hr=73,
    )
    bundle = _bundle_with_sleeps([primary, nap], day_start, day_end)

    summary = build_summary(bundle)
    sleep_summary = summary["sleep"]

    assert sleep_summary["has_primary"] is True
    assert sleep_summary["primary_minutes"] == 428
    assert sleep_summary["primary_window"] == {"start": primary["start"], "end": primary["end"]}
    assert sleep_summary["primary_stage_minutes"] == {"deep": 16, "rem": 102, "light": 310, "awake": 105}
    assert sleep_summary["primary_efficiency"] == 80
    assert sleep_summary["primary_avg_hr"] == 66
    assert sleep_summary["primary_avg_hrv"] == 18
    assert sleep_summary["primary_lowest_hr"] == 58
    assert sleep_summary["nap_count"] == 1
    assert sleep_summary["nap_minutes"] == 138


def test_build_summary_no_sleep_leaves_primary_fields_null():
    day_start = datetime(2026, 2, 26, 4, 0)
    day_end = datetime(2026, 2, 27, 4, 0)
    bundle = _bundle_with_sleeps([], day_start, day_end)

    sleep_summary = build_summary(bundle)["sleep"]
    assert sleep_summary["has_primary"] is False
    assert sleep_summary["primary_window"] is None
    assert sleep_summary["primary_stage_minutes"] is None
    assert sleep_summary["primary_efficiency"] is None
