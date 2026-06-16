"""Summary shaping for bundles (bundler/summary.py).

Focuses on the enriched summary.sleep block: stage minutes, efficiency, and
HR/HRV pulled from the classified primary sleep.
"""

from datetime import datetime

from daystar.bundler.summary import (
    _sleep_stage_minutes,
    build_physiology_summary,
    build_stress_summary,
    build_summary,
    classify_sleep_periods,
)


def _series(items):
    return {"start": None, "interval_seconds": 5.0, "items": items}


def _event(hr=None, hrv=None):
    series = {}
    if hr is not None:
        series["hr"] = _series(hr)
    if hrv is not None:
        series["hrv"] = _series(hrv)
    return {"series": series}


def test_physiology_hr_minmax_span_sources_but_avg_is_apple_only():
    daily_hr = [{"bpm": 60}, {"bpm": 70}]  # apple background, mean 65
    sleeps = [_event(hr=[50, 110, None])]  # event extremes, with a gap
    sessions = [_event(hr=[90], hrv=[40, 20])]
    workouts = [_event(hr=[160])]

    phys = build_physiology_summary(daily_hr, sleeps, sessions, workouts, apple_metrics=None)

    assert phys["daily_hr_sample_count"] == 2
    # min/max span every source (50 from sleep, 160 from workout)...
    assert phys["hr"]["min"] == 50
    assert phys["hr"]["max"] == 160
    # ...but avg uses only the evenly-spaced Apple background samples.
    assert phys["hr"]["avg"] == 65.0
    assert phys["hr"]["observation_count"] == 6  # 2 + 2 (gap dropped) + 1 + 1
    assert phys["hr"]["sources"] == ["apple_daily", "sleep", "session", "workout"]


def test_physiology_hrv_from_oura_arrays_and_apple_sdnn_separate():
    sleeps = [_event(hrv=[30, 10])]
    sessions = [_event(hrv=[40, 20])]

    phys = build_physiology_summary(
        [], sleeps, sessions, [], apple_metrics={"apple_hrv_sdnn": 43.0}
    )

    assert phys["hrv"]["min"] == 10
    assert phys["hrv"]["max"] == 40
    assert phys["hrv"]["avg"] == 25.0
    assert phys["hrv"]["sources"] == ["sleep", "session"]
    # Apple's lone daily scalar is surfaced separately, not folded into the dist.
    assert phys["hrv_sdnn_daily"] == 43.0


def test_physiology_avg_hr_none_without_apple_background():
    # HR present only from events -> extremes known, but no unbiased day average.
    phys = build_physiology_summary([], [_event(hr=[80, 120])], [], [], apple_metrics=None)
    assert phys["hr"]["min"] == 80
    assert phys["hr"]["max"] == 120
    assert phys["hr"]["avg"] is None
    assert phys["hrv"]["min"] is None
    assert phys["hrv_sdnn_daily"] is None


def test_physiology_all_empty():
    phys = build_physiology_summary([], [], [], [], apple_metrics=None)
    assert phys["hr"] == {
        "min": None,
        "max": None,
        "avg": None,
        "observation_count": 0,
        "sources": [],
    }
    assert phys["hrv"]["observation_count"] == 0
    assert phys["hrv_sdnn_daily"] is None


def _stress(zone):
    return {"zone": zone, "timestamp": None, "source": "oura_screenshot"}


def test_build_stress_summary_rolls_up_zone_minutes_and_transitions():
    samples = [
        _stress(z) for z in ["relaxed", "relaxed", "engaged", "engaged", "relaxed", "stressed"]
    ]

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
        "metrics": {"oura": None, "apple": None, "derived": None},
        "timeseries": {"daily_hr_samples": [], "stress_samples": []},
    }


def test_sleep_stage_minutes_converts_seconds():
    sleep = _sleep(
        "x",
        None,
        None,
        sleep_seconds=0,
        deep_seconds=1620,
        rem_seconds=7380,
        light_seconds=25020,
        awake_seconds=2610,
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
        deep_seconds=960,
        rem_seconds=6120,
        light_seconds=18630,
        awake_seconds=6348,
        efficiency=80,
        avg_hr=66,
        avg_hrv=18,
        lowest_hr=58,
    )
    nap = _sleep(
        "nap",
        datetime(2026, 2, 26, 19, 45),
        datetime(2026, 2, 26, 22, 47),
        sleep_seconds=8310,
        efficiency=76,
        avg_hr=73,
    )
    bundle = _bundle_with_sleeps([primary, nap], day_start, day_end)

    summary = build_summary(bundle)
    sleep_summary = summary["sleep"]

    assert sleep_summary["has_primary"] is True
    assert sleep_summary["primary_minutes"] == 428
    assert sleep_summary["primary_window"] == {"start": primary["start"], "end": primary["end"]}
    assert sleep_summary["primary_stage_minutes"] == {
        "deep": 16,
        "rem": 102,
        "light": 310,
        "awake": 105,
    }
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
