"""Database queries for building a per-day bundle."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from daystar.assembler.common import normalize_timeseries_array
from daystar.core.database import DbSession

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


def _normalize_rows(
    rows: list[dict[str, Any]], json_fields: tuple[str, ...]
) -> list[dict[str, Any]]:
    for row in rows:
        for key in json_fields:
            _normalize_series_field(row, key)
    return rows


def fetch_sleeps_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    rows = session.query(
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
    # hr/hrv/motion/hypnogram are all stored as JSON series
    # ({interval, items, timestamp}); decode and normalize their timestamps
    # uniformly. (motion/hypnogram used to be raw digit strings — see
    # assembler/fetch_oura.py:build_phase_series.)
    return _normalize_rows(rows, ("hr_array", "hrv_array", "motion_array", "hypnogram"))


def fetch_sessions_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    rows = session.query(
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


def fetch_workouts_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    rows = session.query(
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


def fetch_food_events_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    return session.query(
        """
        SELECT
            m.id,
            m.start_ts,
            m.end_ts,
            m.food_id,
            m.qty,
            m.details,
            f.food_name AS food_name,
            f.food_type AS food_type,
            f.qualifiers,
            -- CAST: the connector returns signed TINYINT as unsigned under the
            -- prepared/binary protocol (this query is parameterized), so a
            -- negative score (-1) would otherwise come back as 255.
            CAST(f.score AS SIGNED) AS score
        FROM foods m
        JOIN food_types f ON f.id = m.food_id
        WHERE m.start_ts >= ? AND m.start_ts < ?
        ORDER BY m.start_ts
        """,
        (day_start, day_end),
    )


def fetch_notes_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    return session.query(
        """
        SELECT
            dn.id,
            dn.ts,
            dn.note_id,
            dn.note_type AS note_type,
            n.content AS note
        FROM notes dn
        JOIN note_content n ON n.id = dn.note_id
        WHERE dn.ts >= ? AND dn.ts < ?
        ORDER BY dn.ts
        """,
        (day_start, day_end),
    )


def fetch_work_sessions_for_window(
    session: DbSession, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    return session.query(
        """
        SELECT
            ws.id,
            ws.start_ts,
            ws.end_ts,
            ws.details,
            ws.type_id,
            wt.item AS work_type,
            wt.details AS work_type_description
        FROM work_sessions ws
        JOIN work_types wt ON wt.id = ws.type_id
        WHERE ws.start_ts < ? AND (ws.end_ts IS NULL OR ws.end_ts > ?)
        ORDER BY ws.start_ts
        """,
        (day_end, day_start),
    )


def fetch_oura_metrics_for_day(session: DbSession, day: date) -> dict[str, Any] | None:
    return session.query("SELECT * FROM oura_metrics WHERE day = ?", (day,), fetch="one")


def fetch_apple_metrics_for_day(session: DbSession, day: date) -> dict[str, Any] | None:
    return session.query("SELECT * FROM apple_metrics WHERE day = ?", (day,), fetch="one")


def fetch_derived_metrics_for_day(session: DbSession, day: date) -> dict[str, Any] | None:
    return session.query("SELECT * FROM derived_metrics WHERE day = ?", (day,), fetch="one")


def fetch_daily_hr_samples_for_day(session: DbSession, day: date) -> list[dict[str, Any]]:
    return session.query(
        """
        SELECT day, sample_ts, bpm, source
        FROM daily_hr_samples
        WHERE day = ?
        ORDER BY sample_ts
        """,
        (day,),
    )


def fetch_stress_samples_for_day(session: DbSession, day: date) -> list[dict[str, Any]]:
    return session.query(
        """
        SELECT day, sample_ts, zone, source
        FROM stress_samples
        WHERE day = ?
        ORDER BY sample_ts
        """,
        (day,),
    )


def fetch_day_sources(session: DbSession, day) -> dict[str, bool]:
    """Return ``{oura, apple, stress}`` source-presence flags for one circadian day."""
    row = session.query(
        """
        SELECT
            MAX(CASE WHEN src = 'oura' THEN 1 ELSE 0 END) AS oura,
            MAX(CASE WHEN src = 'apple' THEN 1 ELSE 0 END) AS apple,
            MAX(CASE WHEN src = 'stress' THEN 1 ELSE 0 END) AS stress
        FROM (
            SELECT day, 'oura' AS src FROM sleeps WHERE day = ?
            UNION ALL SELECT day, 'oura' FROM sessions WHERE day = ?
            UNION ALL SELECT day, 'oura' FROM oura_metrics WHERE day = ?
            UNION ALL SELECT day, 'apple' FROM workouts WHERE day = ?
            UNION ALL SELECT day, 'apple' FROM apple_metrics WHERE day = ?
            UNION ALL SELECT day, 'apple' FROM daily_hr_samples WHERE day = ?
            UNION ALL SELECT day, 'stress' FROM stress_samples WHERE day = ?
        ) AS source_days
        """,
        (day, day, day, day, day, day, day),
        fetch="one",
    )
    return {
        "oura": bool(row and row["oura"]),
        "apple": bool(row and row["apple"]),
        "stress": bool(row and row["stress"]),
    }


def fetch_days_with_data(session: DbSession) -> list[dict[str, Any]]:
    """Return per-day source-presence rows for every circadian day with data."""
    rows = session.query(
        """
        SELECT
            day,
            MAX(CASE WHEN src = 'oura' THEN 1 ELSE 0 END) AS oura,
            MAX(CASE WHEN src = 'apple' THEN 1 ELSE 0 END) AS apple,
            MAX(CASE WHEN src = 'stress' THEN 1 ELSE 0 END) AS stress
        FROM (
            SELECT day, 'oura' AS src FROM sleeps
            UNION ALL SELECT day, 'oura' FROM sessions
            UNION ALL SELECT day, 'oura' FROM oura_metrics
            UNION ALL SELECT day, 'apple' FROM workouts
            UNION ALL SELECT day, 'apple' FROM apple_metrics
            UNION ALL SELECT day, 'apple' FROM daily_hr_samples
            UNION ALL SELECT day, 'stress' FROM stress_samples
        ) AS source_days
        GROUP BY day
        ORDER BY day
        """
    )
    for row in rows:
        row["oura"] = bool(row["oura"])
        row["apple"] = bool(row["apple"])
        row["stress"] = bool(row["stress"])
    return rows
