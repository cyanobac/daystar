#!/usr/bin/env python3
"""
importer/import_sleeps.py
"""

import json
import logging

logger = logging.getLogger(__name__)


def import_sleeps(session, day, payload, do_delete=False):
    records = payload.get("sleep", [])
    if not records:
        logger.debug("no sleep records for %s", day)
        return 0

    if do_delete:
        logger.debug("deleting existing sleep records for %s", day)
        session.execute("DELETE FROM sleeps WHERE day = ?", (day,))

    rows = [
        (
            day,
            rec["period_id"],
            rec["start_ts"],  # already ISO string
            rec["end_ts"],  # already ISO string
            rec.get("in_bed_duration"),
            rec.get("sleep_duration"),
            rec.get("light_duration"),
            rec.get("deep_duration"),
            rec.get("rem_duration"),
            rec.get("awake_duration"),
            rec.get("efficiency"),
            rec.get("avg_hr"),
            rec.get("avg_hrv"),
            rec.get("lowest_hr"),
            rec.get("session_type"),
            json.dumps(rec.get("hr")),  # JSON series {interval, items, timestamp}
            json.dumps(rec.get("hrv")),  # JSON series
            json.dumps(rec.get("motion")),  # JSON series (was a raw digit string)
            json.dumps(rec.get("hypnogram")),  # JSON series (was a raw digit string)
        )
        for rec in records
    ]

    inserted = session.execute_many(
        """
        INSERT IGNORE INTO sleeps (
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
            session_type,
            hr_array,
            hrv_array,
            motion_array,
            hypnogram
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )

    # rowcount reflects rows actually inserted; INSERT IGNORE skips duplicates.
    count = inserted if inserted >= 0 else len(rows)
    logger.info("imported %d sleep records", count)
    return count
