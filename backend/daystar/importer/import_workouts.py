#!/usr/bin/env python3
"""
importer/import_workouts.py
"""

import json
import logging

logger = logging.getLogger(__name__)


def import_workouts(cursor, day, payload, do_delete=False):
    records = payload.get("workouts", [])
    if not records:
        logger.debug("no workout records for %s", day)
        return 0

    if do_delete:
        logger.debug("deleting existing workout records for %s", day)
        cursor.execute("DELETE FROM workouts WHERE day = ?", (day,))

    count = 0

    for rec in records:
        cursor.execute(
            """
            INSERT IGNORE INTO workouts (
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
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                rec["workout_id"],
                day,
                rec["start_ts"],  # already ISO string
                rec["end_ts"],  # already ISO string
                rec.get("workout_type"),
                rec.get("distance_mi"),
                rec.get("pace_min_per_mile"),
                rec.get("avg_hr"),
                rec.get("max_hr"),
                rec.get("hr_drift"),
                rec.get("elevation_gain"),
                rec.get("energy") or rec.get("calories"),
                rec.get("cal_per_min"),
                rec.get("cal_per_mile"),
                rec.get("avg_cadence"),
                rec.get("avg_power"),
                json.dumps(rec.get("splits")),
                json.dumps(rec.get("hr")),
            ),
        )

        count += 1

    logger.info("imported %d workout records", count)
    return count
