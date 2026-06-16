#!/usr/bin/env python3
"""
importer/import_sessions.py
"""

import json
import logging

logger = logging.getLogger(__name__)


def import_sessions(session, day, payload, do_delete=False):
    records = payload.get("sessions", [])
    if not records:
        logger.debug("no session records for %s", day)
        return 0

    if do_delete:
        logger.debug("deleting existing session records for %s", day)
        session.execute("DELETE FROM sessions WHERE day = ?", (day,))

    rows = [
        (
            day,
            rec["session_id"],
            rec.get("session_type"),
            rec["start_ts"],  # already ISO string
            rec["end_ts"],  # already ISO string
            rec.get("lowest_hr"),
            rec.get("avg_hr"),
            rec.get("avg_hrv"),
            rec.get("mood"),
            json.dumps(rec.get("hr")),
            json.dumps(rec.get("hrv")),
            json.dumps(rec.get("motion")),
        )
        for rec in records
    ]

    inserted = session.execute_many(
        """
        INSERT IGNORE INTO sessions (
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )

    # rowcount reflects rows actually inserted; INSERT IGNORE skips duplicates.
    count = inserted if inserted >= 0 else len(rows)
    logger.info("imported %d session records", count)
    return count
