#!/usr/bin/env python3
"""
Health data assembler - Main orchestration script.

Fetches health and fitness data from multiple sources (Apple Health, Oura API),
normalizes timestamps and field names, and assembles unified per-day JSON payloads
for database import.

Usage:
    python -m assembler.assemble [OPTIONS] START_DATE END_DATE [WORKOUTS_PATH]
    
Options:
    --force         Overwrite existing output files
    --summary       Print summary of assembled data
    --dry-run       Show what would be written without creating files
    --verbose       Print detailed progress information
    
Examples:
    # Assemble data for a date range, using default workouts/ directory
    python -m assembler.assemble 2026-02-14 2026-02-14
    
    # Use a specific workouts file and show summary
    python -m assembler.assemble --summary 2025-10-01 2025-10-31 workouts/workouts_2025_10_2026_01.json
    
    # Dry run to preview what would be created
    python -m assembler.assemble --dry-run --verbose 2026-02-10 2026-02-13
"""

import sys
import os
import json
from datetime import datetime, timedelta
from typing import Dict, List

from daystar.assembler.common import serialize_for_json
from daystar.core.cli_helpers import parse_day_pair, parse_zero_one_two_day_args
from daystar.assembler.common import normalize_daily_hr_block
from daystar.assembler.fetch_apple import fetch_workouts_auto, fetch_daily_hr
from daystar.assembler.fetch_oura import (
    fetch_sleep, 
    fetch_sessions, 
    fetch_daily_metrics,
    fetch_daily_readiness,
)

def format_timestamp(ts: str) -> str:
    """
    Format ISO8601 timestamp for display.
    
    Args:
        ts: ISO8601 timestamp string
        
    Returns:
        Human-readable timestamp like "2026-02-12 05:08"
    """
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ts

def extract_apple_context(payload):
    ctx = payload # payload.get("context") or {}
    # print("extract_apple_context ctx", ctx)
    return {
        "apple_resting_hr": ctx.get("restingHR"),
        "apple_hrv_sdnn": ctx.get("hrvSDNN"),
        "apple_vo2max": ctx.get("vo2Max"),
        "apple_walking_hr": ctx.get("walkingHR"),
        "apple_cardio_recovery": ctx.get("cardioRecovery"),
    }

def extract_apple_context_for_day(workouts_for_day):
    """
    Return the first Apple context block found in the day's workouts.
    Apple context is identical across workouts for the same day.
    """
    for w in workouts_for_day:
        ctx = w.get("context")
        if ctx:
            return ctx
    return None


def extract_daily_hr_for_day(workouts_for_day):
    """
    Return the first daily_hr block found in the day's workouts.
    daily_hr is identical across workouts for the same day.
    """
    for w in workouts_for_day:
        print("w:", w)
        hr = w.get("daily_hr")
        if hr:
            return hr
    return None


def assemble(
    start_str: str, 
    end_str: str, 
    workouts_path_str: str, 
    verbose: bool = False
) -> Dict[str, Dict]:
    """
    Assemble unified health data payloads for a date range.
    """

    start, end = parse_day_pair(start_str, end_str, start_name="START", end_name="END")

    if verbose:
        print(f"\n=== Fetching data for {start} to {end} ===\n")

    # ------------------------------------------------------------
    # Bulk fetch from all sources
    # ------------------------------------------------------------
    sleep_by_day = fetch_sleep(start, end, verbose=verbose)
    sessions_by_day = fetch_sessions(start, end, verbose=verbose)
    workouts_by_day = fetch_workouts_auto(start, end, workouts_path_str, verbose=verbose)
    metrics_by_day = fetch_daily_metrics(start, end, verbose=verbose)
    readiness_by_day = fetch_daily_readiness(start, end, verbose=verbose)
    daily_hr_by_day = fetch_daily_hr(start, end, workouts_path_str, verbose=verbose)

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def extract_apple_context_for_day(workouts_for_day):
        for w in workouts_for_day:
            ctx = w.get("context")
            if ctx:
                return ctx
        return None

    def normalize_daily_hr_block(dh):
        if not dh:
            return None

        samples_out = []
        for s in dh.get("samples", []):
            ts = s.get("timestamp")
            bpm = s.get("bpm")
            if ts is None or bpm is None:
                continue
            dt = datetime.fromtimestamp(ts)
            samples_out.append({
                "bpm": bpm,
                "timestamp": dt,
            })

        return {
            "avg_hr": dh.get("avg_hr"),
            "min_hr": dh.get("min_hr"),
            "max_hr": dh.get("max_hr"),
            "sample_count": dh.get("sample_count"),
            "samples": samples_out,
        }

    # ------------------------------------------------------------
    # Build unified payloads
    # ------------------------------------------------------------
    results = {}
    day = start

    while day <= end + timedelta(days=1):
        day_str = day.isoformat()

        workouts_for_day = workouts_by_day.get(day_str, [])

        # -----------------------------
        # Apple context
        # -----------------------------
        raw_context = extract_apple_context_for_day(workouts_for_day)
        context = extract_apple_context(raw_context) if raw_context else {}

        # -----------------------------
        # Apple daily HR
        # -----------------------------
        raw_daily_hr = daily_hr_by_day.get(day_str)
        daily_hr = normalize_daily_hr_block(raw_daily_hr) if raw_daily_hr else None

        # if verbose:
        #    print(f"[assemble] {day_str} daily_hr:", daily_hr)

        # -----------------------------
        # Final payload
        # -----------------------------
        results[day_str] = {
            "day": day_str,
            "sleep": sleep_by_day.get(day_str, []),
            "sessions": sessions_by_day.get(day_str, []),
            "workouts": workouts_for_day,
            "metrics": metrics_by_day.get(day_str, None),
            "readiness": readiness_by_day.get(day_str, None),
            "context": context,
            "daily_hr": daily_hr,
        }

        day += timedelta(days=1)

    return results



def print_summary(day_payloads: Dict[str, Dict]) -> None:
    """
    Print a summary of assembled data counts per day.
    
    Args:
        day_payloads: Dict of assembled day payloads from assemble_days()
    """
    print("\n=== Summary ===")
    for day_str, payload in sorted(day_payloads.items()):
        metrics = payload.get("metrics")
        metrics_str = "metrics" if metrics else "no metrics"
        readiness = payload.get("readiness")
        readiness_str = "readiness" if readiness else "no readiness"
        
        print(
            f"  {day_str}: "
            f"{len(payload['sleep'])} sleep, "
            f"{len(payload['sessions'])} sessions, "
            f"{len(payload['workouts'])} workouts, "
            f"{metrics_str}"
            f"{readiness_str}"
        )


def print_dry_run_info(day_payloads: Dict[str, Dict], output_dir: str) -> None:
    """
    Print detailed information about what would be written in a dry run.
    
    Args:
        day_payloads: Dict of assembled day payloads
        output_dir: Directory where files would be written
    """
    print("\n=== Dry Run - No Files Written ===")
    print(f"Output directory: {output_dir}\n")

    for day_str, payload in sorted(day_payloads.items()):
        sleep = payload["sleep"]
        sessions = payload["sessions"]
        workouts = payload["workouts"]
        metrics = payload["metrics"]
        readiness = payload.get("readiness")

        out_path = os.path.join(output_dir, f"day_{day_str}.json")
        payload_size = len(json.dumps(serialize_for_json(payload)))

        # Collect all timestamps for range display
        timestamps = []
        for s in sleep:
            timestamps.extend([s["start_ts"], s["end_ts"]])
        for s in sessions:
            timestamps.extend([s["start_ts"], s["end_ts"]])
        for w in workouts:
            timestamps.extend([w["start_ts"], w["end_ts"]])

        timestamps = sorted(timestamps) if timestamps else []

        print(f"  {day_str}")
        print(f"    Would write: {out_path}")
        print(f"    Payload size: {payload_size:,} bytes")
        print(f"    Sleep: {len(sleep)}, Sessions: {len(sessions)}, "
              f"Workouts: {len(workouts)}")
        
        if metrics:
            print(f"    Metrics: {metrics.get('day_summary', 'N/A')}")
        
        if readiness:
            print(f"    Readiness: {readiness.get('day_summary', 'N/A')}")
        
        if timestamps:
            print(f"    Time range: {format_timestamp(timestamps[0].isoformat())} "
                  f"to {format_timestamp(timestamps[-1].isoformat())}")
        else:
            print("    WARNING: No timestamped data for this day")
        
        print()


def write_payloads(
    day_payloads: Dict[str, Dict], 
    output_dir: str, 
    force: bool = False
) -> None:
    """
    Write assembled payloads to JSON files.
    
    Creates one file per day: day_YYYY-MM-DD.json
    
    Args:
        day_payloads: Dict of assembled day payloads
        output_dir: Directory to write files to
        force: If True, overwrite existing files; if False, skip them
    """
    os.makedirs(output_dir, exist_ok=True)

    for day_str, payload in sorted(day_payloads.items()):
        out_path = os.path.join(output_dir, f"day_{day_str}.json")

        if os.path.exists(out_path) and not force:
            print(f"Skipping existing file: {out_path} (use --force to overwrite)")
            continue

        # Convert datetime objects to ISO8601 strings
        payload = serialize_for_json(payload)

        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        print(f"Wrote {out_path}")


def parse_args(args: List[str]) -> tuple:
    """
    Parse command-line arguments.
    
    Args:
        args: Command-line argument list (typically sys.argv[1:])
        
    Returns:
        Tuple of (flags_dict, positional_args)
        where flags_dict contains boolean flags and positional_args
        contains START, END, and optional WORKOUTS_PATH
    """
    flags = {
        "force": False,
        "summary": False,
        "dry_run": False,
        "verbose": False,
    }

    # Extract flags
    while args and args[0].startswith("--"):
        flag = args[0]
        if flag in ("--force", "-f"):
            flags["force"] = True
        elif flag == "--summary":
            flags["summary"] = True
        elif flag == "--dry-run":
            flags["dry_run"] = True
        elif flag == "--verbose":
            flags["verbose"] = True
        else:
            print(f"Unknown flag: {flag}", file=sys.stderr)
            sys.exit(1)
        args = args[1:]

    return flags, args


def main():
    """Main entry point for the assembler."""
    args = sys.argv[1:]

    if "--help" in args or "-h" in args:
        print(__doc__)
        sys.exit(0)

    # Parse arguments
    flags, positional = parse_args(args)

    # Validate positional arguments
    if len(positional) > 3:
        print("Error: Accepts [START [END [WORKOUTS_PATH]]]", file=sys.stderr)
        print(__doc__)
        sys.exit(1)

    start_arg = positional[0] if len(positional) >= 1 else None
    end_arg = positional[1] if len(positional) >= 2 else None
    workouts_path_str = positional[2] if len(positional) == 3 else "workouts"

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, "START", "END")
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        print(__doc__)
        sys.exit(1)

    start_str, end_str = start_day.isoformat(), end_day.isoformat()

    # Assemble data
    try:
        day_payloads = assemble(
            start_str, end_str, workouts_path_str, 
            verbose=flags["verbose"]
        )
    except Exception as e:
        print(f"Error assembling data: {e}", file=sys.stderr)
        sys.exit(1)

    # Print summary if requested
    if flags["summary"]:
        print_summary(day_payloads)

    # Handle dry-run mode
    if flags["dry_run"]:
        out_dir = os.path.join(os.path.dirname(__file__), "..", "assemblies")
        out_dir = os.path.abspath(out_dir)
        print_dry_run_info(day_payloads, out_dir)
        return

    # Write output files
    out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "assemblies")
    out_dir = os.path.abspath(out_dir)
    
    write_payloads(day_payloads, out_dir, force=flags["force"])


if __name__ == "__main__":
    main()
