"""
metrics_helpers.py

Pure extraction + aggregation helpers for building the daily_metrics row.
No SQL, no DB writes, no side effects.
"""

from datetime import datetime

from daystar.config import settings
from daystar.core.circadian import find_circadian_day

DEBUG = settings.DEBUG


# ------------------------------------------------------------
# OURA DAILY STRESS
# ------------------------------------------------------------
def extract_oura_stress(payload):
    rec = payload.get("metrics") or {}
    return {
        "stress_high": rec.get("stress_high"),
        "recovery_high": rec.get("recovery_high"),
        "sr_summary": rec.get("sr_summary"),
    }


# ------------------------------------------------------------
# OURA READINESS
# ------------------------------------------------------------
def extract_oura_readiness(payload):
    r = payload.get("readiness") or {}
    return {
        "readiness_score": r.get("readiness_score"),
        "hrv_balance": r.get("hrv_balance"),
        "activity_balance": r.get("activity_balance"),
        "body_temperature": r.get("body_temperature"),
        "previous_day_activity": r.get("previous_day_activity"),
        "previous_night": r.get("previous_night"),
        "recovery_index": r.get("recovery_index"),
        "resting_hr_score": r.get("resting_heart_rate_score"),
        "sleep_balance": r.get("sleep_balance"),
        "sleep_regularity": r.get("sleep_regularity"),
        "temperature_deviation": r.get("temperature_deviation"),
        "temperature_trend_deviation": r.get("temperature_trend_deviation"),
    }


# ------------------------------------------------------------
# NIGHTLY SLEEP AGGREGATES (Oura sleep)
# ------------------------------------------------------------
def extract_sleep_aggregates(payload):
    sleep_list = payload.get("sleep") or []
    if not sleep_list:
        return {}

    # Choose the longest sleep period as the “main” one
    main = max(sleep_list, key=lambda s: s.get("sleep_duration") or 0)
    # print(f"extract_sleep_aggregates: main sleep period: {main}")

    return {
        "nightly_sleep_duration": main.get("sleep_duration"),
        "nightly_efficiency": main.get("efficiency"),
        "nightly_avg_hr": main.get("avg_hr"),
        "nightly_lowest_hr": main.get("lowest_hr"),
        "nightly_avg_hrv": main.get("avg_hrv"),
        "nightly_respiratory_rate": main.get("respiratory_rate"),
    }


# ------------------------------------------------------------
# APPLE LONG-TERM PHYSIOLOGY (from workout context)
# ------------------------------------------------------------
def extract_apple_context(payload):
    ctx = payload.get("context") or {}
    return {
        "apple_resting_hr": ctx.get("apple_resting_hr"),
        "apple_hrv_sdnn": ctx.get("apple_hrv_sdnn"),
        "apple_vo2max": ctx.get("apple_vo2max"),
        "apple_walking_hr": ctx.get("apple_walking_hr"),
        "apple_cardio_recovery": ctx.get("apple_cardio_recovery"),
    }


# ------------------------------------------------------------
# APPLE DAILY HR AGGREGATES (from daily_hr block)
# ------------------------------------------------------------
def extract_apple_daily_hr(payload):
    dh = payload.get("daily_hr") or {}
    return {
        "daily_avg_hr": dh.get("avg_hr"),
        "daily_min_hr": dh.get("min_hr"),
        "daily_max_hr": dh.get("max_hr"),
        "daily_hr_sample_count": dh.get("sample_count"),
    }


# ------------------------------------------------------------
# RAW HR SAMPLES (for daily_hr_samples table)
# ------------------------------------------------------------
def parse_any_timestamp(ts):
    if isinstance(ts, datetime):
        return ts

    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts)

    if isinstance(ts, str):
        # Try strict ISO8601 first
        try:
            return datetime.fromisoformat(ts)
        except ValueError:
            pass

        # Try removing Z suffix
        if ts.endswith("Z"):
            try:
                return datetime.fromisoformat(ts[:-1])
            except ValueError:
                pass

        # Try fractional seconds with Z
        if "." in ts and ts.endswith("Z"):
            base, _ = ts[:-1].split(".", 1)
            try:
                return datetime.fromisoformat(base)
            except ValueError:
                pass

        # Last resort: strip everything after seconds
        try:
            return datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            pass

    raise ValueError(f"Unrecognized timestamp format: {ts}")


def extract_daily_hr_samples(payload, _calendar_day):
    """
    Convert Apple daily_hr samples into DB-ready rows:
      - circadian day assignment
      - datetime parsing
      - bpm normalization
    """

    dh = payload.get("daily_hr") or {}
    samples = dh.get("samples") or []
    out = []

    for s in samples:
        ts = s.get("timestamp")
        bpm = s.get("bpm")
        if ts is None or bpm is None:
            continue

        # Parse timestamp (string or datetime)
        if isinstance(ts, str):
            dt = datetime.fromisoformat(ts)
        else:
            dt = ts

        # Assign circadian day
        circadian_day = find_circadian_day(dt, None)

        # Normalize bpm
        bpm_int = int(round(bpm))

        out.append(
            {
                "day": circadian_day,  # <-- circadian day, not calendar day
                "sample_ts": dt,
                "bpm": bpm_int,
                "source": "apple_daily",
            }
        )

    return out


# ------------------------------------------------------------
# BUILD PER-SOURCE METRICS ROWS
# ------------------------------------------------------------
def build_oura_metrics_row(day, payload):
    """Oura-sourced daily metrics: stress, readiness, nightly sleep aggregates."""
    row = {"day": day}
    row.update(extract_oura_stress(payload))
    row.update(extract_oura_readiness(payload))
    row.update(extract_sleep_aggregates(payload))
    return row


def build_apple_metrics_row(day, payload):
    """Apple-sourced daily metrics: long-term physiology and daily HR aggregates."""
    row = {"day": day}
    row.update(extract_apple_context(payload))
    row.update(extract_apple_daily_hr(payload))
    return row
