#!/usr/bin/env python3
"""
importer/import_sleeps.py
"""
import json

from daystar.config import settings
DEBUG = settings.DEBUG

def import_sleeps(cursor, day, payload, do_delete=False):
    records = payload.get("sleep", [])
    if not records:
        print(f"No sleep records for {day}")
        return 0
    
    if do_delete:
        print(f"Deleting existing sleep records for {day}...")
        cursor.execute("DELETE FROM sleeps WHERE day = ?", (day,))


    count = 0

    for rec in records:
        cursor.execute("""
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
        (
            day,
            rec["period_id"],
            rec["start_ts"],          # already ISO string
            rec["end_ts"],            # already ISO string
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
            json.dumps(rec.get("hr")),     # still JSON array
            json.dumps(rec.get("hrv")),    # still JSON array
            rec.get("motion"),             # now TEXT, store raw string
            rec.get("hypnogram"),          # now TEXT, store raw string
        )

        )

        count += 1

    print(f"Imported {count} sleep records")
    return count

