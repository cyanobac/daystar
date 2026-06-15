"""
Apple HealthKit workout data fetching and normalization.

Loads workout data from exported JSON files (either per-day or multi-day format),
normalizes timestamps to naive local time, and assigns workouts to circadian days.
"""

import os
import json
from datetime import date, timedelta
from typing import Dict, List

from daystar.assembler.common import to_naive_local, normalize_hr_array, normalize_daily_hr_block
from daystar.core.circadian import find_circadian_day


def is_day_export_envelope(item: Dict) -> bool:
    if not isinstance(item, dict):
        return False
    return "workouts" in item and (
        "date" in item or "daily_hr" in item or "context" in item
    )


def iter_workout_wrappers(raw: List[Dict]):
    """
    Yield workout wrapper-like dicts from either format.

    Old format item:
      {workout, arrays, splits, context, daily_hr}

    New format item (DayExport envelope):
      {date, context, workouts: [{workout, arrays, splits}], daily_hr}
    """
    if raw and is_day_export_envelope(raw[0]):
        for envelope in raw:
            if not isinstance(envelope, dict):
                continue

            day_context = envelope.get("context")
            workouts = envelope.get("workouts") or []

            for wrapper in workouts:
                if not isinstance(wrapper, dict):
                    continue

                # New format stores context at day level.
                if day_context is not None and "context" not in wrapper:
                    merged = dict(wrapper)
                    merged["context"] = day_context
                    yield merged
                else:
                    yield wrapper
    else:
        for wrapper in raw:
            if isinstance(wrapper, dict):
                yield wrapper


def iter_daily_hr_blocks(raw: List[Dict]):
    """
    Yield (day_date, day_key, daily_hr_block) tuples from either old or new format.
    """
    if raw and is_day_export_envelope(raw[0]):
        for envelope in raw:
            if not isinstance(envelope, dict):
                continue

            daily_hr = envelope.get("daily_hr")
            if not daily_hr:
                continue

            unix_date = daily_hr.get("date")
            if unix_date is None:
                unix_date = envelope.get("date")
            if unix_date is None:
                continue

            dt = to_naive_local(unix_date)
            day_date = dt.date()
            yield day_date, day_date.isoformat(), daily_hr
    else:
        for wrapper in raw:
            if not isinstance(wrapper, dict):
                continue

            daily_hr = wrapper.get("daily_hr")
            if not daily_hr:
                continue

            unix_date = daily_hr.get("date")
            if unix_date is None:
                continue

            dt = to_naive_local(unix_date)
            day_date = dt.date()
            yield day_date, day_date.isoformat(), daily_hr

def fetch_daily_hr(
    start_day: date,
    end_day: date,
    workouts_path: str,
    verbose: bool = False,
) -> Dict[str, Dict]:
    """
    Fetch raw Apple daily_hr blocks for each day in [start_day, end_day].

    For per-day files:
      - Each file is a list of wrappers; we take the first wrapper with 'daily_hr'.

    For multi-day files:
      - Each wrapper may contain 'daily_hr' with a 'date' UNIX timestamp.
      - We convert that to local date and key by that day.
    """
    results: Dict[str, Dict] = {}

    # Directory case: per-day files
    if os.path.isdir(workouts_path):
        if verbose:
            print(f"[daily_hr] Loading per-day daily_hr from {workouts_path}")

        day = start_day
        while day <= end_day:
            day_str = day.isoformat()
            filename = os.path.join(workouts_path, f"workouts_{day_str}.json")

            if not os.path.exists(filename):
                if verbose:
                    print(f"[daily_hr] No file found for {day_str}")
                day += timedelta(days=1)
                continue

            if verbose:
                print(f"[daily_hr] Loading {filename}")

            with open(filename, "r") as f:
                raw = json.load(f)

            daily_hr = None
            for _, _, dh in iter_daily_hr_blocks(raw):
                if dh:
                    daily_hr = dh
                    break

            if daily_hr:
                results[day_str] = daily_hr

            day += timedelta(days=1)

        return results

    # File case: single multi-day JSON
    if verbose:
        print(f"[daily_hr] Loading multi-day daily_hr from {workouts_path}")

    if not os.path.exists(workouts_path):
        raise FileNotFoundError(f"Workout file not found: {workouts_path}")

    with open(workouts_path, "r") as f:
        raw = json.load(f)

    if not isinstance(raw, list):
        raise ValueError(f"Workout file {workouts_path} must contain a JSON list")

    for day_date, day_key, dh in iter_daily_hr_blocks(raw):
        # Only keep if in requested range
        if not (start_day <= day_date <= end_day):
            continue

        # If multiple wrappers have the same daily_hr, first one wins
        if day_key not in results:
            results[day_key] = dh

    return results


def normalize_workout_record(wrapper: Dict, day_str: str, verbose: bool = False) -> Dict:
    item = wrapper.get("workout")
    if not item:
        return None

    # Convert UNIX timestamps to naive local
    start_ts = to_naive_local(item["start_time"])
    end_ts = to_naive_local(item["end_time"])

    # Extract and normalize HR array
    hr_array = wrapper.get("arrays", {}).get("hr_array")
    hr_array = normalize_hr_array(hr_array, is_unix_list=True)

    # Extract Apple context block (if present)
    context = wrapper.get("context")

    return {
        "workout_id": item.get("workout_id"),

        # Timestamps
        "start_ts": start_ts,
        "end_ts": end_ts,

        # Workout details
        "workout_type": item.get("activity"),
        "energy": item.get("calories"),
        "distance_mi": item.get("distance_mi"),
        "pace_min_per_mile": item.get("pace_min_per_mile"),

        # Heart rate metrics
        "avg_hr": item.get("avg_hr"),
        "max_hr": item.get("max_hr"),

        # HR time-series
        "hr": hr_array,

        # Apple physiology context
        "context": context,
    }


def fetch_workouts_from_directory(
    workouts_dir: str, 
    start_day: date, 
    end_day: date, 
    verbose: bool = False
) -> Dict[str, List[Dict]]:
    """
    Load workouts from per-day JSON files in a directory.
    
    Expected file naming: workouts_YYYY-MM-DD.json
    
    Args:
        workouts_dir: Directory containing per-day workout files
        start_day: First date to load (inclusive)
        end_day: Last date to load (inclusive)
        verbose: If True, print file loading progress
        
    Returns:
        Dict mapping date strings to lists of normalized workout dicts
    """
    if verbose:
        print(f"[workouts] Loading per-day workout files from {workouts_dir}")

    # Initialize results for each day
    results = {
        (start_day + timedelta(days=i)).isoformat(): []
        for i in range((end_day - start_day).days + 1)
    }

    day = start_day
    while day <= end_day:
        day_str = day.isoformat()
        filename = os.path.join(workouts_dir, f"workouts_{day_str}.json")

        if not os.path.exists(filename):
            if verbose:
                print(f"[workouts] No file found for {day_str}")
            day += timedelta(days=1)
            continue

        if verbose:
            print(f"[workouts] Loading {filename}")

        with open(filename, "r") as f:
            raw = json.load(f)

        # Process workout wrappers from either old or new file shape
        for wrapper in iter_workout_wrappers(raw):
            normalized = normalize_workout_record(wrapper, day_str, verbose)
            if normalized:
                results[day_str].append(normalized)

        day += timedelta(days=1)

    return results


def fetch_workouts_from_file(
    workouts_file: str, 
    start_day: date, 
    end_day: date, 
    verbose: bool = False
) -> Dict[str, List[Dict]]:
    """
    Load workouts from a single multi-day JSON file.
    
    Assigns each workout to its circadian day (04:00 to 04:00 next day) based on
    overlap calculation.
    
    Args:
        workouts_file: Path to multi-day workout JSON file
        start_day: First date to include (inclusive)
        end_day: Last date to include (inclusive)
        verbose: If True, print processing details
        
    Returns:
        Dict mapping date strings to lists of normalized workout dicts
        
    Raises:
        FileNotFoundError: If workouts_file doesn't exist
        ValueError: If file doesn't contain a JSON list
    """
    if verbose:
        print(f"[workouts] Loading multi-day workouts from {workouts_file}")

    if not os.path.exists(workouts_file):
        raise FileNotFoundError(f"Workout file not found: {workouts_file}")

    with open(workouts_file, "r") as f:
        raw = json.load(f)

    if not isinstance(raw, list):
        raise ValueError(f"Workout file {workouts_file} must contain a JSON list")

    if verbose:
        shape = "day envelopes" if (raw and is_day_export_envelope(raw[0])) else "workout wrappers"
        print(f"[workouts] Loaded {len(raw)} {shape}")

    # Initialize results for each circadian day
    results = {
        (start_day + timedelta(days=i)).isoformat(): []
        for i in range((end_day - start_day).days + 1)
    }

    for wrapper in iter_workout_wrappers(raw):
        normalized = normalize_workout_record(wrapper, "multi-day", verbose)
        if not normalized:
            continue

        start_ts = normalized["start_ts"]
        end_ts = normalized["end_ts"]

        # Determine circadian day assignment.
        # Workouts are keyed by start time, so pass end_ts=None.
        circadian_day = find_circadian_day(start_ts, None)

        if verbose:
            print(f"[workouts] {start_ts} -- {end_ts} -> circadian day: {circadian_day}")

        # Only include if within requested range (+ 1 day buffer)
        if not (start_day <= circadian_day <= end_day + timedelta(days=1)):
            continue
        
        day_str = circadian_day.isoformat()

        results[day_str].append(normalized)

    return results


def fetch_workouts_auto(
    start_day: date, 
    end_day: date, 
    workouts_path: str, 
    verbose: bool = False
) -> Dict[str, List[Dict]]:
    """
    Auto-detect workout data format and load appropriately.
    
    Determines whether workouts_path points to:
    - A directory containing per-day files (workouts_YYYY-MM-DD.json)
    - A single multi-day JSON file
    
    Then delegates to the appropriate loading function.
    
    Args:
        start_day: First date to load (inclusive)
        end_day: Last date to load (inclusive)
        workouts_path: Path to directory or file
        verbose: If True, print processing details
        
    Returns:
        Dict mapping date strings to lists of normalized workout dicts
        
    Example:
        >>> workouts = fetch_workouts_auto(
        ...     date(2026, 2, 12), 
        ...     date(2026, 2, 13),
        ...     "workouts/",
        ...     verbose=True
        ... )
        >>> len(workouts["2026-02-12"])
        1
    """
    # Check if path is a directory
    if os.path.isdir(workouts_path):
        return fetch_workouts_from_directory(
            workouts_path, start_day, end_day, verbose
        )
    else:
        # Treat as single multi-day file
        return fetch_workouts_from_file(
            workouts_path, start_day, end_day, verbose
        )


# Deprecated: kept for backward compatibility
def fetch_workouts(
    start_day: date, 
    end_day: date, 
    workouts_path: str, 
    verbose: bool = False
) -> Dict[str, List[Dict]]:
    """
    Load workouts from a multi-day file.
    
    DEPRECATED: Use fetch_workouts_auto() instead, which auto-detects the format.
    
    This function is maintained for backward compatibility but delegates to
    fetch_workouts_from_file().
    """
    return fetch_workouts_from_file(workouts_path, start_day, end_day, verbose)
