"""Normalize raw DB rows into stable bundle-facing DTOs."""

from __future__ import annotations

from typing import Any


def normalize_series(series: Any, source: str | None = None) -> Any:
    """Shape a raw {interval, items, timestamp} series into the bundle DTO.

    ``source`` tags the series' provenance/resolution tier so a renderer can
    merge HR across sources by precedence (see docs/bundle-contract.md). Point
    ``i`` is at ``start + i * interval_seconds``; ``items`` may contain nulls
    (gaps).
    """
    if not isinstance(series, dict):
        return series

    return {
        "start": series.get("timestamp"),
        "interval_seconds": series.get("interval"),
        "items": series.get("items") or [],
        "source": source,
    }


def normalize_sleep(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["period_id"],
        "source_day": row.get("day"),
        "source": row.get("source"),
        "session_type": row.get("session_type"),
        "start": row.get("start_ts"),
        "end": row.get("end_ts"),
        "durations": {
            "in_bed_seconds": row.get("in_bed_duration"),
            "sleep_seconds": row.get("sleep_duration"),
            "light_seconds": row.get("light_duration"),
            "deep_seconds": row.get("deep_duration"),
            "rem_seconds": row.get("rem_duration"),
            "awake_seconds": row.get("awake_duration"),
        },
        "metrics": {
            "efficiency": row.get("efficiency"),
            "avg_hr": row.get("avg_hr"),
            "avg_hrv": row.get("avg_hrv"),
            "lowest_hr": row.get("lowest_hr"),
            "restless_periods": row.get("restless_periods"),
        },
        "series": {
            "hr": normalize_series(row.get("hr_array"), "oura_sleep"),
            "hrv": normalize_series(row.get("hrv_array"), "oura_sleep"),
            "motion": normalize_series(row.get("motion_array"), "oura_sleep"),
            "stages": normalize_series(row.get("hypnogram"), "oura_sleep"),
        },
    }


def normalize_session(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["session_id"],
        "source_day": row.get("day"),
        "type": row.get("session_type"),
        "start": row.get("start_ts"),
        "end": row.get("end_ts"),
        "mood": row.get("mood"),
        "metrics": {
            "lowest_hr": row.get("lowest_hr"),
            "avg_hr": row.get("avg_hr"),
            "avg_hrv": row.get("avg_hrv"),
        },
        "series": {
            "hr": normalize_series(row.get("hr_array"), "oura_session"),
            "hrv": normalize_series(row.get("hrv_array"), "oura_session"),
            "motion": normalize_series(row.get("motion_array"), "oura_session"),
        },
    }


def normalize_workout(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["workout_id"],
        "source_day": row.get("day"),
        "type": row.get("session_type"),
        "start": row.get("start_ts"),
        "end": row.get("end_ts"),
        "distance_mi": row.get("distance_mi"),
        "pace_min_per_mile": row.get("pace_min_per_mile"),
        "metrics": {
            "avg_hr": row.get("avg_hr"),
            "max_hr": row.get("max_hr"),
            "hr_drift": row.get("hr_drift"),
            "elevation_gain": row.get("elevation_gain"),
            "calories": row.get("calories"),
            "cal_per_min": row.get("cal_per_min"),
            "cal_per_mile": row.get("cal_per_mile"),
            "avg_cadence": row.get("avg_cadence"),
            "avg_power": row.get("avg_power"),
        },
        "series": {
            "splits": row.get("splits_array"),
            "hr": normalize_series(row.get("hr_array"), "apple_workout"),
        },
    }


def normalize_food_event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "start": row.get("start_ts"),
        "end": row.get("end_ts"),
        "qty": row.get("qty"),
        "details": row.get("details"),
        "food": {
            "id": row.get("food_id"),
            "name": row.get("food_name"),
            "type": row.get("food_type"),
            "qualifiers": row.get("qualifiers"),
            "score": row.get("score"),
        },
    }


# notes.note_type is a TINYINT (0=Day, 1=Week, 2=Month, 3=Year — see
# database/schema.sql). The bundle + API expose the period as a label string so
# nothing downstream deals with the magic numbers; the notes router maps back.
NOTE_TYPE_BY_CODE = {0: "day", 1: "week", 2: "month", 3: "year"}
NOTE_TYPE_BY_LABEL = {label: code for code, label in NOTE_TYPE_BY_CODE.items()}


def normalize_note(row: dict[str, Any]) -> dict[str, Any]:
    code = row.get("note_type")
    return {
        "id": row["id"],
        "timestamp": row.get("ts"),
        "note_id": row.get("note_id"),
        # Map the stored TINYINT to its period label; unknown/None pass through.
        "note_type": NOTE_TYPE_BY_CODE.get(code, code),
        "text": row.get("note"),
    }


def normalize_work_session(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "start": row.get("start_ts"),
        "end": row.get("end_ts"),
        "details": row.get("details"),
        "work_type": {
            "id": row.get("type_id"),
            "name": row.get("work_type"),
            "description": row.get("work_type_description"),
        },
    }


def normalize_metrics_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None

    return {
        key: value
        for key, value in row.items()
        if key not in {"day", "day_id", "fetched_at", "updated_at", "computed_at"}
    }


def normalize_daily_hr_sample(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "timestamp": row.get("sample_ts"),
        "bpm": row.get("bpm"),
        "source": row.get("source"),
    }


def normalize_stress_sample(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "timestamp": row.get("sample_ts"),
        "zone": row.get("zone"),
        "source": row.get("source"),
    }
