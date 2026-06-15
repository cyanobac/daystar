#!/usr/bin/env python3
"""
importer/import_sessions.py
"""
import json

from daystar.config import settings
DEBUG = settings.DEBUG

def import_sessions(cursor, day, payload, do_delete=False):
    records = payload.get("sessions", [])
    if not records:
        print(f"No session records for {day}")
        return 0

    if do_delete:
        print(f"Deleting existing session records for {day}...") 
        cursor.execute("DELETE FROM sessions WHERE day = ?", (day,))

    count = 0

    for rec in records:
        cursor.execute("""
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
        """, (
            day,
            rec["session_id"],
            rec.get("session_type"),
            rec["start_ts"],          # already ISO string
            rec["end_ts"],            # already ISO string
            rec.get("lowest_hr"),
            rec.get("avg_hr"),
            rec.get("avg_hrv"),
            rec.get("mood"),
            json.dumps(rec.get("hr")),
            json.dumps(rec.get("hrv")),
            json.dumps(rec.get("motion")),
        ))

        count += 1

    print(f"Imported {count} session records")
    return count
