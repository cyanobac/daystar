"""Database queries for building a per-day bundle."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from daystar.assembler.common import normalize_timeseries_array
from daystar.core.database import db_query

logger = logging.getLogger(__name__)


def _decode_jsonish(value: Any) -> Any:
    if value is None or isinstance(value, (dict, list)):
        return value

    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8")

    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value

    return value


def _normalize_series_field(row: dict[str, Any], key: str) -> None:
    value = _decode_jsonish(row.get(key))
    if isinstance(value, dict):
        value = normalize_timeseries_array(value)
    row[key] = value


def _normalize_rows(rows: list[dict[str, Any]], json_fields: tuple[str, ...]) -> list[dict[str, Any]]:
    for row in rows:
        for key in json_fields:
            _normalize_series_field(row, key)
    return rows


def fetch_sleeps_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    rows = db_query(
        """
        SELECT
            day,
            period_id,
            start_ts,
            end_ts,
            in_bed_duration,
            sleep_duration,
            light_duration,
            deep_duration,
            rem_duration,
            awake_duration,
            efficiency,
            avg_hr,
            avg_hrv,
            lowest_hr,
            restless_periods,
            session_type,
            source,
            hr_array,
            hrv_array,
            motion_array,
            hypnogram
        FROM sleeps
        WHERE end_ts > ? AND start_ts < ?
        ORDER BY start_ts
        """,
        (day_start, day_end),
    )
    # NOTE: sleeps.motion_array is a TEXT per-epoch digit string (e.g. "2332…"),
    # not JSON like the session/workout arrays. Running it through the JSON
    # decoder would parse that string into a giant integer, so it stays raw and
    # is excluded from the decode list here (hypnogram is likewise left raw).
    return _normalize_rows(rows, ("hr_array", "hrv_array"))


def fetch_sessions_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    rows = db_query(
        """
        SELECT
            day,
            session_id,
            session_type,
            start_ts,
            end_ts,
            lowest_hr,
            avg_hr,
            avg_hrv,
            mood,
            hr_array,
            hrv_array,
            motion_array
        FROM sessions
        WHERE end_ts > ? AND start_ts < ?
        ORDER BY start_ts
        """,
        (day_start, day_end),
    )
    return _normalize_rows(rows, ("hr_array", "hrv_array", "motion_array"))


def fetch_workouts_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    rows = db_query(
        """
        SELECT
            workout_id,
            day,
            start_ts,
            end_ts,
            session_type,
            distance_mi,
            pace_min_per_mile,
            avg_hr,
            max_hr,
            hr_drift,
            elevation_gain,
            calories,
            cal_per_min,
            cal_per_mile,
            avg_cadence,
            avg_power,
            splits_array,
            hr_array
        FROM workouts
        WHERE end_ts > ? AND start_ts < ?
        ORDER BY start_ts
        """,
        (day_start, day_end),
    )
    return _normalize_rows(rows, ("splits_array", "hr_array"))


def fetch_food_events_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    return db_query(
        """
        SELECT
            m.id,
            m.start_ts,
            m.end_ts,
            m.food_id,
            m.qty,
            m.details,
            f.name AS food_name,
            f.type AS food_type,
            f.qualifiers,
            f.score
        FROM meals m
        JOIN foods f ON f.id = m.food_id
        WHERE m.start_ts >= ? AND m.start_ts < ?
        ORDER BY m.start_ts
        """,
        (day_start, day_end),
    )


def fetch_notes_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    return db_query(
        """
        SELECT
            dn.id,
            dn.ts,
            dn.note_id,
            dn.type AS note_type,
            n.note
        FROM daily_notes dn
        JOIN notes n ON n.id = dn.note_id
        WHERE dn.ts >= ? AND dn.ts < ?
        ORDER BY dn.ts
        """,
        (day_start, day_end),
    )


def fetch_work_sessions_for_window(day_start: datetime, day_end: datetime) -> list[dict[str, Any]]:
    return db_query(
        """
        SELECT
            ws.id,
            ws.start_ts,
            ws.end_ts,
            ws.context,
            ws.details,
            ws.type_id,
            wt.item AS work_type,
            wt.description AS work_type_description
        FROM work_sessions ws
        JOIN work_types wt ON wt.id = ws.type_id
        WHERE ws.start_ts < ? AND (ws.end_ts IS NULL OR ws.end_ts > ?)
        ORDER BY ws.start_ts
        """,
        (day_end, day_start),
    )


def fetch_oura_metrics_for_day(day: date) -> dict[str, Any] | None:
    return db_query("SELECT * FROM oura_metrics WHERE day = ?", (day,), fetch="one")


def fetch_apple_metrics_for_day(day: date) -> dict[str, Any] | None:
    return db_query("SELECT * FROM apple_metrics WHERE day = ?", (day,), fetch="one")


def fetch_derived_metrics_for_day(day: date) -> dict[str, Any] | None:
    return db_query("SELECT * FROM derived_metrics WHERE day = ?", (day,), fetch="one")


def fetch_daily_hr_samples_for_day(day: date) -> list[dict[str, Any]]:
    return db_query(
        """
        SELECT day, sample_ts, bpm, source
        FROM daily_hr_samples
        WHERE day = ?
        ORDER BY sample_ts
        """,
        (day,),
    )


def fetch_stress_bins_for_day(day: date) -> list[dict[str, Any]]:
    return db_query(
        """
        SELECT bin_index, zone
        FROM daily_stress_bins
        WHERE day_id = ?
        ORDER BY bin_index
        """,
        (day,),
    )


def fetch_stress_summary_for_day(day: date) -> dict[str, Any] | None:
    return db_query(
        """
        SELECT
            day_id,
            stressed_minutes,
            engaged_minutes,
            relaxed_minutes,
            restored_minutes,
            dominant_zone,
            transition_count
        FROM daily_stress_summary
        WHERE day_id = ?
        """,
        (day,),
        fetch="one",
    )
