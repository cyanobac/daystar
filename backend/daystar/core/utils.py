#!/usr/bin/env python3
# common/utils.py
import sys
import datetime
from datetime import datetime, timedelta
from dateutil import parser
from dateutil.parser import isoparse

from zoneinfo import ZoneInfo

from datetime import datetime
from zoneinfo import ZoneInfo

def iso_to_local_naive(iso_str):
    dt = datetime.fromisoformat(iso_str)  # timezone-aware
    local = dt.astimezone(ZoneInfo("America/Phoenix"))
    return local.replace(tzinfo=None)

def extract_minutes(value):
    """Convert seconds or minutes to integer minutes."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(round(value / 60))
    return None

def parse_datetime(s):
    """Parse an ISO8601 datetime string into an aware datetime."""
    if not s:
        return None
    # isoparse handles Z, offsets, etc.
    return isoparse(s)

def parse_local_ts(s: str) -> datetime:
    """Parse ISO8601 string → aware datetime → naive local datetime."""
    if not s:
        return None

    dt = isoparse(s)  # aware
    if dt.tzinfo is not None:
        dt = dt.astimezone()  # convert to local timezone
        dt = dt.replace(tzinfo=None)  # strip tzinfo → naive local

    return dt


def parse_args():
    """
    Returns (start_date, end_date) or (None, None) if no range was provided.
    Dates must be in YYYY-MM-DD format.
    """
    if len(sys.argv) == 1:
        return None, None  # no arguments → today's data

    if len(sys.argv) != 3:
        print("Usage: python3 get_session.py [START_DATE END_DATE]", file=sys.stderr)
        sys.exit(1)

    start, end = sys.argv[1], sys.argv[2]
    return start, end


def fmt_activity(s):
    if not s:
        return ""

    # Remove the HKWorkoutActivityType prefix
    if s.startswith("HKWorkoutActivityType"):
        s = s[len("HKWorkoutActivityType"):]

    s = s.lower()

    # Remove trailing "ing" if present
    if s.endswith("ing") and len(s) > 3:
        s = s[:-3]

    # Special case: "cycl" → "cycle"
    if s == "cycl":
        s = "cycle"

    return s.capitalize()

def fmt_time(t):
    """Format an ISO timestamp or datetime into a human-friendly time."""
    if not t:
        return ""

    # Accept either a string or a datetime object
    if isinstance(t, str):
        try:
            # Strip timezone if present
            base = t.split(".")[0]
            dt = datetime.datetime.fromisoformat(base)
        except Exception:
            return t  # fallback: return raw string
    else:
        dt = t

    return dt.strftime("%-I:%M %p")  # e.g., 4:49 PM


def to_ampm(ts):
    """
    Convert an ISO timestamp (e.g., "2026-01-12T23:15:00Z") to a human time
    string like "11:15 PM".

    Returns None for false input. If parsing fails, returns the original value.
    """
    if not ts:
        return None
    try:
        s = ts
        # Normalize trailing Z (UTC) into a parseable offset for fromisoformat.
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        # datetime.fromisoformat handles strings like "YYYY-MM-DDTHH:MM:SS+00:00"
        dt = datetime.datetime.fromisoformat(s)
        # Assume UTC if naive
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        # Convert to local time
        local_dt = dt.astimezone()
        # %-I removes leading zero on Linux; on systems that don't support it,
        # Python will raise; fallback is handled by the except branch below.
        return local_dt.strftime("%-I:%M %p")
    except Exception:
        try:
            # Try a common format without timezone
            dt = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S")
            # Assume UTC if naive
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            local_dt = dt.astimezone()
            return local_dt.strftime("%-I:%M %p")
        except Exception:
            # If all parsing fails, return the original string to avoid data loss.
            return ts

def to_hhmm(total_seconds):
    """
    Convert seconds → HH:MM (zero‑padded).
    Seconds are floor‑rounded down to minutes.
    """
    if total_seconds is None:
        return ""

    total_seconds = int(total_seconds)
    if total_seconds < 0:
        total_seconds = 0

    minutes_total = total_seconds // 60
    hours = minutes_total // 60
    minutes = minutes_total % 60

    return f"{hours:02d}:{minutes:02d}"

def pick(obj, keys):
    """
    Helper to find the first existing key in 'keys' inside dict 'obj'.
    Returns the value for that key, or None if none exist.

    Useful because API fields can have different names across versions.
    """
    for k in keys:
        if isinstance(obj, dict) and k in obj:
            return obj[k]
    return None

def parse_int(v):
    try:
        if v is None or v == "":
            return None
        return int(v)
    except Exception:
        return None

def parse_float_to_int(v):
    try:
        if v is None:
            return None
        v = v.strip()
        if v == "" or float(v) == 0.0:
            return None
        return round(float(v))
    except Exception:
        return None

def normalize_iso_timestamp(value):
    if not value:
        return None
    try:
        dt = parser.isoparse(value)
        # Convert timezone-aware → naive local time
        if dt.tzinfo:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        return None

def parse_dt(s):
    return datetime.fromisoformat(s)
