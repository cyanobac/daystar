"""Summary and classification helpers for bundles."""

from __future__ import annotations

from typing import Any


def _elapsed_minutes(start_ts, end_ts) -> int | None:
    if start_ts is None or end_ts is None:
        return None
    return int((end_ts - start_ts).total_seconds() // 60)


def sleep_minutes(sleep: dict[str, Any]) -> int | None:
    duration_seconds = (sleep.get("durations") or {}).get("sleep_seconds")
    if duration_seconds is not None:
        return int(duration_seconds // 60)
    return _elapsed_minutes(sleep.get("start"), sleep.get("end"))


def event_minutes(event: dict[str, Any]) -> int | None:
    return _elapsed_minutes(event.get("start"), event.get("end"))


def _seconds_to_minutes(seconds) -> int | None:
    if seconds is None:
        return None
    return int(seconds // 60)


STRESS_ZONES = ("stressed", "engaged", "relaxed", "restored")
STRESS_SAMPLE_MINUTES = 15


def build_stress_summary(stress_samples: list[dict[str, Any]]) -> dict[str, Any]:
    """Roll up the 15-minute stress points into a per-day summary.

    Each sample represents a 15-minute slot. ``transition_count`` counts zone
    changes between chronologically consecutive samples (the query orders by
    timestamp); gaps between samples are not bridged.
    """
    zone_minutes = dict.fromkeys(STRESS_ZONES, 0)
    transitions = 0
    prev_zone = None

    for sample in stress_samples:
        zone = sample.get("zone")
        if zone in zone_minutes:
            zone_minutes[zone] += STRESS_SAMPLE_MINUTES
        if prev_zone is not None and zone != prev_zone:
            transitions += 1
        prev_zone = zone

    dominant_zone = (
        max(zone_minutes, key=lambda zone: zone_minutes[zone])
        if any(zone_minutes.values())
        else None
    )

    return {
        "sample_count": len(stress_samples),
        "coverage_minutes": len(stress_samples) * STRESS_SAMPLE_MINUTES,
        "zone_minutes": zone_minutes,
        "dominant_zone": dominant_zone,
        "transition_count": transitions,
    }


def _series_values(series: Any) -> list[float]:
    """Numeric items from a normalized series dict, dropping gaps (None)."""
    if not isinstance(series, dict):
        return []
    return [v for v in (series.get("items") or []) if isinstance(v, (int, float))]


def _event_series_values(events: list[dict[str, Any]], key: str) -> list[float]:
    return [v for event in events for v in _series_values((event.get("series") or {}).get(key))]


def build_physiology_summary(
    daily_hr_samples: list[dict[str, Any]],
    sleeps: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    workouts: list[dict[str, Any]],
    apple_metrics: dict[str, Any] | None,
) -> dict[str, Any]:
    """Day-level HR + HRV scalars across sources.

    HR ``min``/``max`` span every source (Apple background samples + sleep,
    session, and workout arrays), but ``avg`` uses only the evenly-spaced Apple
    background samples — an unbiased day baseline, since event HR is clustered in
    a few windows and would skew a naive mean. (A proper time-weighted average
    belongs to the future merged-resolution HR series.) HRV traces come only from
    Oura sleep + sessions; Apple's lone daily SDNN scalar is surfaced separately
    rather than folded into the distribution.
    """
    apple_hr = [sample["bpm"] for sample in daily_hr_samples if sample.get("bpm") is not None]
    hr_by_source = {
        "apple_daily": apple_hr,
        "sleep": _event_series_values(sleeps, "hr"),
        "session": _event_series_values(sessions, "hr"),
        "workout": _event_series_values(workouts, "hr"),
    }
    all_hr = [value for values in hr_by_source.values() for value in values]

    hrv_by_source = {
        "sleep": _event_series_values(sleeps, "hrv"),
        "session": _event_series_values(sessions, "hrv"),
    }
    all_hrv = [value for values in hrv_by_source.values() for value in values]

    return {
        "daily_hr_sample_count": len(daily_hr_samples),
        "hr": {
            "min": min(all_hr) if all_hr else None,
            "max": max(all_hr) if all_hr else None,
            "avg": (sum(apple_hr) / len(apple_hr)) if apple_hr else None,
            "observation_count": len(all_hr),
            "sources": [name for name, values in hr_by_source.items() if values],
        },
        "hrv": {
            "min": min(all_hrv) if all_hrv else None,
            "max": max(all_hrv) if all_hrv else None,
            "avg": (sum(all_hrv) / len(all_hrv)) if all_hrv else None,
            "observation_count": len(all_hrv),
            "sources": [name for name, values in hrv_by_source.items() if values],
        },
        "hrv_sdnn_daily": (apple_metrics or {}).get("apple_hrv_sdnn"),
    }


def _sleep_stage_minutes(sleep: dict[str, Any]) -> dict[str, int | None]:
    durations = sleep.get("durations") or {}
    return {
        "deep": _seconds_to_minutes(durations.get("deep_seconds")),
        "rem": _seconds_to_minutes(durations.get("rem_seconds")),
        "light": _seconds_to_minutes(durations.get("light_seconds")),
        "awake": _seconds_to_minutes(durations.get("awake_seconds")),
    }


def classify_sleep_periods(
    sleeps: list[dict[str, Any]],
    day_start,
    day_end,
) -> dict[str, Any]:
    sleeps = sorted(sleeps, key=lambda item: item["start"])

    woke_today = [sleep for sleep in sleeps if day_start < sleep["end"] <= day_end]
    carryover = [sleep for sleep in sleeps if sleep["start"] < day_end and sleep["end"] > day_end]

    primary = None
    if woke_today:
        primary = max(
            woke_today,
            key=lambda item: (sleep_minutes(item) or -1, item["end"]),
        )

    naps = [sleep for sleep in woke_today if primary is None or sleep["id"] != primary["id"]]

    return {
        "all": sleeps,
        "primary_id": primary["id"] if primary else None,
        "nap_ids": [sleep["id"] for sleep in naps],
        "carryover_ids": [sleep["id"] for sleep in carryover],
    }


def build_summary(bundle: dict[str, Any]) -> dict[str, Any]:
    sleeps_by_id = {sleep["id"]: sleep for sleep in bundle["sleep"]["all"]}
    primary_sleep = sleeps_by_id.get(bundle["sleep"]["primary_id"])
    naps = [
        sleeps_by_id[sleep_id]
        for sleep_id in bundle["sleep"]["nap_ids"]
        if sleep_id in sleeps_by_id
    ]
    workouts = bundle["workouts"]
    sessions = bundle["sessions"]
    work_sessions = bundle["work"]
    daily_hr_samples = bundle["timeseries"]["daily_hr_samples"]
    stress_samples = bundle["timeseries"]["stress_samples"]

    primary_metrics = (primary_sleep.get("metrics") or {}) if primary_sleep else {}

    return {
        "sources": bundle["sources"],
        "sleep": {
            "has_primary": primary_sleep is not None,
            "primary_minutes": sleep_minutes(primary_sleep) if primary_sleep else None,
            "primary_window": (
                {"start": primary_sleep.get("start"), "end": primary_sleep.get("end")}
                if primary_sleep
                else None
            ),
            "primary_stage_minutes": _sleep_stage_minutes(primary_sleep) if primary_sleep else None,
            "primary_efficiency": primary_metrics.get("efficiency"),
            "primary_avg_hr": primary_metrics.get("avg_hr"),
            "primary_avg_hrv": primary_metrics.get("avg_hrv"),
            "primary_lowest_hr": primary_metrics.get("lowest_hr"),
            "nap_count": len(naps),
            "nap_minutes": sum(sleep_minutes(nap) or 0 for nap in naps),
            "carryover_count": len(bundle["sleep"]["carryover_ids"]),
        },
        "sessions": {
            "count": len(sessions),
            "total_minutes": sum(event_minutes(session) or 0 for session in sessions),
        },
        "workouts": {
            "count": len(workouts),
            "total_minutes": sum(event_minutes(workout) or 0 for workout in workouts),
            "total_distance_mi": sum(workout.get("distance_mi") or 0.0 for workout in workouts),
        },
        "meals": {"count": len(bundle["meals"])},
        "coffee": {"count": len(bundle["coffee"])},
        "notes": {"count": len(bundle["notes"])},
        "work": {
            "count": len(work_sessions),
            "total_minutes": sum(event_minutes(session) or 0 for session in work_sessions),
        },
        "physiology": build_physiology_summary(
            daily_hr_samples,
            bundle["sleep"]["all"],
            sessions,
            workouts,
            bundle["metrics"]["apple"],
        ),
        "stress": build_stress_summary(stress_samples),
    }
