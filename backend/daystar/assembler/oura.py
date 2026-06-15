#!/usr/bin/env python3
"""
Oura assembler — fetches sleep, sessions, daily stress, and readiness from the
Oura API and writes one normalized JSON file per circadian day to
backend/assemblies/oura/day_YYYY-MM-DD.json.

Usage:
    python -m daystar.assembler.oura [--force] [--summary] [--dry-run] [--verbose] [START [END]]

With no dates it defaults to today; one date means a single day; END is inclusive.
"""

import sys
from datetime import timedelta
from typing import Dict

from daystar.core.cli_helpers import parse_day_pair
from daystar.assembler.fetch_oura import (
    fetch_sleep,
    fetch_sessions,
    fetch_daily_metrics,
    fetch_daily_readiness,
)
from daystar.assembler.runner import run_assembler


def assemble_oura(start_str: str, end_str: str) -> Dict[str, Dict]:
    """Build per-day Oura payloads for the date range (plus the crossover day)."""
    start, end = parse_day_pair(start_str, end_str, start_name="START", end_name="END")

    sleep_by_day = fetch_sleep(start, end)
    sessions_by_day = fetch_sessions(start, end)
    metrics_by_day = fetch_daily_metrics(start, end)
    readiness_by_day = fetch_daily_readiness(start, end)

    payloads: Dict[str, Dict] = {}
    day = start
    while day <= end + timedelta(days=1):
        day_str = day.isoformat()
        payloads[day_str] = {
            "day": day_str,
            "sleep": sleep_by_day.get(day_str, []),
            "sessions": sessions_by_day.get(day_str, []),
            "metrics": metrics_by_day.get(day_str),
            "readiness": readiness_by_day.get(day_str),
        }
        day += timedelta(days=1)

    return payloads


def main():
    run_assembler(sys.argv[1:], source="oura", assemble_fn=assemble_oura, usage=__doc__)


if __name__ == "__main__":
    main()
