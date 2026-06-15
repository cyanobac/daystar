#!/usr/bin/env python3
"""
importer/import.py
"""
import sys
import json
import os
import logging
from datetime import datetime, timedelta
from daystar.core.database import get_connection
from daystar.core.cli_helpers import parse_zero_one_two_day_args
from daystar.core.logging_setup import configure_logging
from daystar.importer.import_sleeps import import_sleeps
from daystar.importer.import_sessions import import_sessions
from daystar.importer.import_workouts import import_workouts
from daystar.importer.import_metrics import import_daily_metrics

logger = logging.getLogger(__name__)

def parse_day_from_payload(payload):
    try:
        return datetime.strptime(payload["day"], "%Y-%m-%d").date()
    except Exception:
        logger.error("payload missing valid 'day' field")
        sys.exit(1)


def generate_day_paths(start_day, end_day, assemblies_dir):
    day = start_day
    paths = []
    while day <= end_day:
        filename = f"day_{day.isoformat()}.json"
        paths.append(os.path.join(assemblies_dir, filename))
        day += timedelta(days=1)
    return paths


def main():

    force = False
    summary = False
    dry_run = False
    verbose = False

    args = sys.argv[1:]   # ← THIS WAS MISSING

    # Parse flags
    while args and args[0].startswith("--"):
        flag = args[0]
        if flag in ("--force", "-f"):
            force = True
        elif flag == "--summary":
            summary = True
        elif flag == "--dry-run":
            dry_run = True
        elif flag == "--verbose":
            verbose = True
        else:
            print(f"Unknown flag: {flag}")
            sys.exit(1)
        args = args[1:]

    configure_logging(verbose)

    # NOW args contains only positional arguments
    if len(args) > 3:
        print("Usage: python -m importer.import [--force] [--summary] [--dry-run] [--verbose] [START [END [ASSEMBLIES_DIR]]]")
        sys.exit(1)

    start_arg = args[0] if len(args) >= 1 else None
    end_arg = args[1] if len(args) >= 2 else None
    assemblies_dir = args[2] if len(args) == 3 else "assemblies"

    do_delete = force
    logger.debug("force mode: %s", "ON" if do_delete else "OFF")

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, start_name="START", end_name="END")
    except ValueError as e:
        logger.error("%s", e)
        sys.exit(1)

    json_paths = generate_day_paths(start_day, end_day, assemblies_dir)
    logger.debug("generated JSON paths for days %s to %s: %s", start_day, end_day, json_paths)

    # ---------------------------------------------------------
    # DB connection
    # ---------------------------------------------------------
    with get_connection() as db:
        cursor = db.cursor()

        # ---------------------------------------------------------
        # Summary accumulator
        # ---------------------------------------------------------
        summary_rows = []

        # ---------------------------------------------------------
        # Process each file
        # ---------------------------------------------------------
        for json_path in json_paths:
            logger.debug("loading %s", json_path)

            if not os.path.exists(json_path):
                logger.error("file not found: %s", json_path)
                continue

            with open(json_path, "r") as f:
                payload = json.load(f)

            day = parse_day_from_payload(payload)

            logger.debug("parsed day: %s", day)

            # Summary-only mode
            if summary:
                summary_rows.append({
                    "day": day,
                    "sleep": len(payload.get("sleep", [])),
                    "sessions": len(payload.get("sessions", [])),
                    "workouts": len(payload.get("workouts", [])),
                    "metrics": 1 if payload.get("metrics") else 0,
                })

            # Dry-run mode
            if dry_run:
                print(f"[dry-run] Would import {json_path} → day {day}")
                continue

            # -----------------------------------------------------
            # Run importers
            # -----------------------------------------------------
            logger.debug("importing sleep for %s", day)
            import_sleeps(cursor, day, payload, do_delete=do_delete)

            logger.debug("importing sessions for %s", day)
            import_sessions(cursor, day, payload, do_delete=do_delete)

            logger.debug("importing workouts for %s", day)
            import_workouts(cursor, day, payload, do_delete=do_delete)

            logger.debug("importing metrics for %s", day)
            import_daily_metrics(cursor, day, payload, do_delete=do_delete)

            db.commit()

            logger.info("imported %s from %s", day, json_path)

    # ---------------------------------------------------------
    # Print summary
    # ---------------------------------------------------------
    if summary:
        print("\nSummary:")
        for row in summary_rows:
            print(
                f"{row['day']}: day,"
                f"{row['sleep']} sleep, "
                f"{row['sessions']} sessions, "
                f"{row['workouts']} workouts  "
                f"{row['metrics']} metrics  "
            )

if __name__ == "__main__":
    main()
