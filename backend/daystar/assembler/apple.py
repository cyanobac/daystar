#!/usr/bin/env python3
"""
Apple assembler — reads exported Apple Health JSON (workouts + daily HR) and
writes one normalized JSON file per circadian day to
backend/assemblies/apple/day_YYYY-MM-DD.json.

Usage:
    python -m daystar.assembler.apple [--force] [--summary] [--dry-run] [--verbose] [START [END [WORKOUTS_PATH]]]

WORKOUTS_PATH is a directory of per-day files or a single multi-day JSON file
(default: backend/workouts/). With no dates it defaults to today; END is inclusive.
"""

import sys
from datetime import timedelta
from typing import Dict, Optional

from daystar.core.cli_helpers import parse_day_pair
from daystar.assembler.common import normalize_daily_hr_block
from daystar.assembler.fetch_apple import fetch_workouts_auto, fetch_daily_hr
from daystar.assembler.runner import run_assembler


def _map_apple_context(raw: Optional[Dict]) -> Dict:
    """Map a raw Apple workout context block to the stored apple_* field names."""
    if not raw:
        return {}
    return {
        "apple_resting_hr": raw.get("restingHR"),
        "apple_hrv_sdnn": raw.get("hrvSDNN"),
        "apple_vo2max": raw.get("vo2Max"),
        "apple_walking_hr": raw.get("walkingHR"),
        "apple_cardio_recovery": raw.get("cardioRecovery"),
    }


def _context_for_day(workouts_for_day) -> Optional[Dict]:
    """Apple context is identical across a day's workouts; return the first found."""
    for workout in workouts_for_day:
        ctx = workout.get("context")
        if ctx:
            return ctx
    return None


def assemble_apple(start_str: str, end_str: str, workouts_path: str) -> Dict[str, Dict]:
    """Build per-day Apple payloads for the date range (plus the crossover day)."""
    start, end = parse_day_pair(start_str, end_str, start_name="START", end_name="END")

    workouts_by_day = fetch_workouts_auto(start, end, workouts_path)
    daily_hr_by_day = fetch_daily_hr(start, end, workouts_path)

    payloads: Dict[str, Dict] = {}
    day = start
    while day <= end + timedelta(days=1):
        day_str = day.isoformat()
        workouts_for_day = workouts_by_day.get(day_str, [])
        payloads[day_str] = {
            "day": day_str,
            "workouts": workouts_for_day,
            "context": _map_apple_context(_context_for_day(workouts_for_day)),
            "daily_hr": normalize_daily_hr_block(daily_hr_by_day.get(day_str)),
        }
        day += timedelta(days=1)

    return payloads


def main():
    run_assembler(
        sys.argv[1:],
        source="apple",
        assemble_fn=assemble_apple,
        usage=__doc__,
        accepts_path=True,
        default_path="workouts",
    )


if __name__ == "__main__":
    main()
