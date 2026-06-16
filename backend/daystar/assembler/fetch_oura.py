"""
Oura API data fetching and normalization.

Fetches sleep periods, meditation sessions, and daily metrics from the Oura API,
normalizes timestamps to naive local time, and assigns records to circadian days.
"""

import logging
from datetime import date, timedelta
from statistics import mean

from daystar.assembler.common import normalize_timeseries_array, to_naive_local
from daystar.assembler.oura_client import fetch_oura_range
from daystar.core.circadian import find_circadian_day

logger = logging.getLogger(__name__)


def extract_numeric_items(series: dict | None) -> list[float]:
    """
    Extract numeric values from Oura time-series data.

    Oura session arrays have this structure:
    {"interval": 5.0, "items": [...], "timestamp": "..."}

    This extracts just the numeric values from the 'items' list,
    filtering out any non-numeric entries.

    Args:
        series: Time-series dict with 'items' key, or None

    Returns:
        List of float values, or empty list if input is None/invalid
    """
    if not series or not isinstance(series, dict):
        return []

    items = series.get("items") or []
    return [float(x) for x in items if isinstance(x, (int, float))]


def build_phase_series(value_30, value_5, start_ts) -> dict | None:
    """Turn an Oura sleep-phase / movement string into a timestamped series.

    Oura encodes sleep stages (``sleep_phase_30_sec`` / ``sleep_phase_5_min``,
    codes 1=deep 2=light 3=rem 4=awake) and motion (``movement_30_sec`` /
    ``movement_5_min``, a 1-4 intensity) as one digit per epoch with no embedded
    interval or timestamp. The 30-second resolution is preferred when present;
    the interval comes from whichever resolution Oura returned and the start from
    ``bedtime_start``. The result mirrors the hr/hrv array shape so the bundler
    can treat all four series uniformly: ``{interval, items, timestamp}`` with
    ``items`` parsed to ints (non-digits -> None).
    """
    if value_30:
        raw, interval = value_30, 30
    elif value_5:
        raw, interval = value_5, 300
    else:
        return None

    items = [int(ch) if ch.isdigit() else None for ch in raw]
    return {"interval": float(interval), "items": items, "timestamp": start_ts}


def compute_session_metrics(item: dict) -> tuple[int | None, int | None, int | None]:
    """
    Compute derived metrics from raw Oura session data.

    Calculates average heart rate, average HRV, and lowest heart rate
    from the time-series arrays in a session record.

    Args:
        item: Raw Oura session dict with 'heart_rate' and 'heart_rate_variability' arrays

    Returns:
        Tuple of (avg_hr, avg_hrv, lowest_hr), each rounded to int or None if unavailable
    """
    hr_values = extract_numeric_items(item.get("heart_rate"))
    hrv_values = extract_numeric_items(item.get("heart_rate_variability"))

    avg_hr = round(mean(hr_values)) if hr_values else None
    avg_hrv = round(mean(hrv_values)) if hrv_values else None
    lowest_hr = round(min(hr_values)) if hr_values else None

    return avg_hr, avg_hrv, lowest_hr


def fetch_sleep(
    start_day: date,
    end_day: date,
) -> dict[str, list[dict]]:
    """
    Fetch and normalize Oura sleep periods for a date range.

    Retrieves all sleep periods from the Oura API, converts timestamps
    to naive local time, and assigns each period to its circadian day
    (04:00 to 04:00 next day).

    Args:
        start_day: First date to fetch (inclusive)
        end_day: Last date to fetch (inclusive)

    Returns:
        Dict mapping date strings ("YYYY-MM-DD") to lists of normalized sleep dicts.
        Each sleep dict contains:
        - start_ts, end_ts: Naive local datetime objects
        - session_type: "long_sleep", "rest", etc.
        - Duration fields: in_bed_duration, sleep_duration, etc. (seconds)
        - Quality metrics: efficiency, avg_hr, avg_hrv, lowest_hr
        - Arrays: hr, hrv (with normalized timestamps)

    Example:
        >>> sleep_data = fetch_sleep(date(2026, 2, 12), date(2026, 2, 13))
        >>> sleep_data["2026-02-12"][0]["start_ts"]
    """
    logger.debug("fetching sleep range %s -> %s", start_day, end_day)

    # Fetch raw Oura data (already paginated by fetch_oura_range)
    raw = fetch_oura_range("sleep", start_day, end_day)
    records = raw.get("data", []) or []

    logger.debug("retrieved %d raw sleep records", len(records))

    # Initialize results dict for each circadian day, plus one extra crossover
    # day (end_day + 1) since sleep is keyed by wake time and the range guard
    # below admits that day.
    results = {
        (start_day + timedelta(days=i)).isoformat(): []
        for i in range((end_day - start_day).days + 2)
    }

    for item in records:
        # Convert vendor timestamps to naive local
        start_ts = to_naive_local(item["bedtime_start"])
        end_ts = to_naive_local(item["bedtime_end"])

        oura_day = to_naive_local(item["day"])

        # Determine which circadian day this sleep period belongs to.
        # Sleep is keyed by wake time (end_ts), so pass start_ts=None.
        circadian_day = find_circadian_day(None, end_ts)

        logger.debug(
            "%s -- %s -> circadian day %s (oura day %s)", start_ts, end_ts, circadian_day, oura_day
        )

        # Only include if within requested range (+ 1 day buffer)
        if not (start_day <= circadian_day <= end_day + timedelta(days=1)):
            logger.debug("skipping sleep period %s -- %s outside requested range", start_ts, end_ts)
            continue

        day_str = circadian_day.isoformat()

        # Normalize time-series arrays
        hr_array = normalize_timeseries_array(item.get("heart_rate"))
        hrv_array = normalize_timeseries_array(item.get("hrv"))

        # Hypnogram (sleep stages) and motion (restlessness) as timestamped
        # series, 30-second resolution preferred over 5-minute.
        hypnogram = build_phase_series(
            item.get("sleep_phase_30_sec"), item.get("sleep_phase_5_min"), start_ts
        )
        motion = build_phase_series(
            item.get("movement_30_sec"), item.get("movement_5_min"), start_ts
        )

        # Build canonical record with DB-aligned field names
        results[day_str].append(
            {
                # Timestamps
                "start_ts": start_ts,
                "end_ts": end_ts,
                # Session classification
                "session_type": item.get("type", "long_sleep"),
                # Duration metrics (seconds)
                "in_bed_duration": item.get("time_in_bed"),
                "sleep_duration": item.get("total_sleep_duration"),
                "light_duration": item.get("light_sleep_duration"),
                "deep_duration": item.get("deep_sleep_duration"),
                "rem_duration": item.get("rem_sleep_duration"),
                "awake_duration": item.get("awake_time"),
                # Quality metrics
                "efficiency": item.get("efficiency"),
                "avg_hr": item.get("average_heart_rate"),
                "avg_hrv": item.get("average_hrv"),
                "lowest_hr": item.get("lowest_heart_rate"),
                # Respiration
                "respiratory_rate": item.get("average_breath"),
                # Identifiers
                "period_id": item["id"],
                # Time-series arrays (with normalized timestamps)
                "hr": hr_array,
                "hrv": hrv_array,
                # Timestamped {interval, items, timestamp} series (see build_phase_series)
                "hypnogram": hypnogram,
                "motion": motion,
            }
        )

    return results


def fetch_sessions(
    start_day: date,
    end_day: date,
) -> dict[str, list[dict]]:
    """
    Fetch and normalize Oura meditation sessions for a date range.

    Retrieves sessions (meditation, rest periods) from the Oura API,
    converts timestamps to naive local time, and assigns each session to its
    circadian day based on start time.

    Args:
        start_day: First date to fetch (inclusive)
        end_day: Last date to fetch (inclusive)

    Returns:
        Dict mapping date strings ("YYYY-MM-DD") to lists of normalized session dicts.
        Each session dict contains:
        - start_ts, end_ts: Naive local datetime objects
        - session_type: "meditation", "breathing", "rest", etc.
        - mood: User-reported mood after session
        - Metrics: avg_hr, avg_hrv, lowest_hr (computed from time-series)
        - Arrays: hr, hrv, motion (with normalized timestamps)

    Example:
        >>> sessions = fetch_sessions(date(2026, 2, 12), date(2026, 2, 13))
        >>> sessions["2026-02-12"][0]["session_type"]
        'meditation'
    """
    logger.debug("fetching session range %s -> %s", start_day, end_day)

    raw = fetch_oura_range("session", start_day, end_day)
    records = raw.get("data", []) or []

    logger.debug("retrieved %d raw session records", len(records))

    # Initialize results dict for each circadian day, plus one extra crossover
    # day (end_day + 1) since the range guard below admits that day.
    results = {
        (start_day + timedelta(days=i)).isoformat(): []
        for i in range((end_day - start_day).days + 2)
    }

    for item in records:
        # Convert vendor timestamps to naive local
        start_ts = to_naive_local(item["start_datetime"])
        end_ts = to_naive_local(item["end_datetime"])

        # Determine circadian day assignment.
        # Sessions are keyed by start time, so pass end_ts=None.
        circadian_day = find_circadian_day(start_ts, None)

        logger.debug("%s -- %s -> circadian day %s", start_ts, end_ts, circadian_day)

        # Only include if within requested range (+ 1 day buffer)
        if not (start_day <= circadian_day <= end_day + timedelta(days=1)):
            continue

        day_str = circadian_day.isoformat()

        # Normalize all time-series arrays
        hr_array = normalize_timeseries_array(item.get("heart_rate"))
        hrv_array = normalize_timeseries_array(item.get("heart_rate_variability"))
        motion_array = normalize_timeseries_array(item.get("motion_count"))

        # Compute derived metrics from time-series data
        avg_hr, avg_hrv, lowest_hr = compute_session_metrics(item)

        # Build canonical record
        results[day_str].append(
            {
                # Identifiers
                "session_id": item["id"],
                # Timestamps
                "start_ts": start_ts,
                "end_ts": end_ts,
                # Classification and mood
                "session_type": item.get("type"),
                "mood": item.get("mood"),
                # Computed metrics
                "avg_hr": avg_hr,
                "avg_hrv": avg_hrv,
                "lowest_hr": lowest_hr,
                # Time-series arrays (with normalized timestamps)
                "hr": hr_array,
                "hrv": hrv_array,
                "motion": motion_array,
            }
        )

    return results


def fetch_daily_readiness(
    start_day: date,
    end_day: date,
) -> dict[str, dict | None]:
    """
    Fetch Oura daily readiness metrics for a date range.
    Matches the actual v2 readiness payload structure.
    """

    logger.debug("fetching readiness %s -> %s", start_day, end_day)

    raw = fetch_oura_range("daily_readiness", start_day, end_day)
    records = raw.get("data", []) or []

    # if verbose:
    # print(f"[daily_readiness] Records: {records}")

    # Initialize empty dict for each calendar day (+ 1 extra for crossover)
    results = {
        (start_day + timedelta(days=i)).isoformat(): None
        for i in range((end_day - start_day).days + 1)
    }

    for item in records:
        day_str = item.get("day")
        if not day_str:
            continue

        if day_str < start_day.isoformat() or day_str > end_day.isoformat():
            continue

        logger.debug("readiness results[%s] <- assigning", day_str)

        contributors = item.get("contributors", {})

        results[day_str] = {
            # Core readiness score
            "readiness_score": item.get("score"),
            # Temperature deviations
            "temperature_deviation": item.get("temperature_deviation"),
            "temperature_trend_deviation": item.get("temperature_trend_deviation"),
            # Contributors (subscores)
            "activity_balance": contributors.get("activity_balance"),
            "body_temperature": contributors.get("body_temperature"),
            "hrv_balance": contributors.get("hrv_balance"),
            "previous_day_activity": contributors.get("previous_day_activity"),
            "previous_night": contributors.get("previous_night"),
            "recovery_index": contributors.get("recovery_index"),
            "resting_heart_rate_score": contributors.get("resting_heart_rate"),
            "sleep_balance": contributors.get("sleep_balance"),
            "sleep_regularity": contributors.get("sleep_regularity"),
            # Raw contributors dict (optional)
            "contributors": contributors,
        }

        # if verbose:
        #     print(f"[daily_readiness] results[{day_str}]: {results[day_str]}")

    return results


def fetch_daily_metrics(
    start_day: date,
    end_day: date,
) -> dict[str, dict | None]:
    """
    Fetch Oura daily summary metrics for a date range.

    Retrieves calendar-day level metrics (stress, recovery scores) from the Oura API.
    Unlike sleep/sessions, these are keyed by calendar date, not circadian day.

    Args:
        start_day: First date to fetch (inclusive)
        end_day: Last date to fetch (inclusive)

    Returns:
        Dict mapping date strings ("YYYY-MM-DD") to metric dicts or None.
        Each metric dict contains:
        - stress_high: Minutes in high stress state
        - recovery_high: Minutes in high recovery state
        - sr_summary: Overall day classification ("restored", "balanced", etc.)

    Example:
        >>> metrics = fetch_daily_metrics(date(2026, 2, 12), date(2026, 2, 13))
        >>> metrics["2026-02-12"]["sr_summary"]
        'restored'
    """
    logger.debug("fetching daily metrics %s -> %s", start_day, end_day)

    raw = fetch_oura_range("daily_stress", start_day, end_day)
    records = raw.get("data", []) or []

    logger.debug("retrieved %d raw daily records", len(records))

    # Initialize empty dict for each calendar day (+ 1 extra for crossover)
    results = {
        (start_day + timedelta(days=i)).isoformat(): None
        for i in range((end_day - start_day).days + 1)
    }

    for item in records:
        day_str = item.get("day")
        if not day_str:
            continue

        # Sanity check: skip records outside requested range
        if day_str < start_day.isoformat() or day_str > end_day.isoformat():
            continue

        logger.debug("assigning metrics for %s", day_str)

        results[day_str] = {
            "stress_high": item.get("stress_high"),
            "recovery_high": item.get("recovery_high"),
            "sr_summary": item.get("day_summary"),
        }

    return results
