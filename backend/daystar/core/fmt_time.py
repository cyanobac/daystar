#!/usr/bin/env python3
"""
core.fmt_time.py

Time formatting helpers.
"""

from datetime import date, datetime, time

# --- helpers ---
def fmt_time(dt):
    if not dt:
        return "--:--"
    return dt.strftime("%I:%M%p").lower()

def fmt_dur(mins):
    if mins is None:
        return "--:--"
    return f"{mins//60:02d}:{mins%60:02d}"

def fmt_pace(sec):
    if sec is None:
        return "--:--"
    sec = int(sec)
    return f"{sec//60:02d}:{sec%60:02d}"

def fmt_float(val):
    if val is None:
        return "--.-"
    return f"{val:>4.1f}"

def parse_dt(value):
    """Best-effort parse for datetime-like values."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None
    return None

def format_human_datetime(value):
    dt = parse_dt(value)
    if dt:
        return dt.strftime("%Y-%m-%d %I:%M %p")
    return str(value) if value is not None else ""

def format_human_date(value):
    dt = parse_dt(value)
    if dt:
        return dt.strftime("%Y-%m-%d")
    return str(value) if value is not None else ""


def format_human_time(value):
    dt = parse_dt(value)
    if dt:
        return dt.strftime("%I:%M %p")

    if isinstance(value, time):
        return value.strftime("%I:%M %p")

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return ""
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                t = datetime.strptime(text, fmt)
                return t.strftime("%I:%M %p")
            except ValueError:
                continue
        return text

    return ""


def format_duration_hhmm(start=None, end=None, seconds=None, minutes=None):
    if seconds is None and minutes is None and start is not None and end is not None:
        start_dt = parse_dt(start)
        end_dt = parse_dt(end)
        if start_dt and end_dt:
            seconds = int((end_dt - start_dt).total_seconds())

    if seconds is None and minutes is not None:
        seconds = int(minutes) * 60

    if seconds is None:
        return ""

    total_minutes = max(0, int(seconds) // 60)
    hours = total_minutes // 60
    mins = total_minutes % 60
    return f"{hours:02d}:{mins:02d}"


def fmt_dt(dt):
    """Format datetime for display."""
    if hasattr(dt, "strftime"):
        return dt.strftime("%Y-%m-%d %H:%M")
    return str(dt)

def fmt_time(dt):
    """Format time-only for display."""
    if hasattr(dt, "strftime"):
        return dt.strftime("%H:%M")
    return str(dt)

def fmt_hm(seconds):
    """Format seconds as xx h xx m."""
    if seconds is None:
        return "—"
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    return f"{h}h {m:02d}m"

def fmt_hhmm(seconds):
    """Format seconds as HH:MM."""
    if seconds is None:
        return "—"
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    return f"{h:02d}:{m:02d}"