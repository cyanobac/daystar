#!/usr/bin/env python3
"""
core.fmt_nums.py

Number formatting helpers.
"""

import datetime

def format_scalar(value):
    """Render scalar values in a consistent readable way."""
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def fmt_float(x, digits=1):
    return f"{x:.{digits}f}" if x is not None else ""

def fmt_duration(d):
    """Format a duration (HH:MM:SS or seconds) into 'Hh Mm'."""
    if d is None:
        return ""

    # Accept timedelta, seconds, or HH:MM:SS strings
    if isinstance(d, datetime.timedelta):
        total = int(d.total_seconds())
    elif isinstance(d, (int, float)):
        total = int(d)
    elif isinstance(d, str):
        try:
            h, m, s = d.split(":")
            total = int(h) * 3600 + int(m) * 60 + int(s)
        except Exception:
            return d  # fallback
    else:
        return ""

    hours = total // 3600
    minutes = (total % 3600) // 60

    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"

def fmt_dur(min):
    """Format a duration (minutes) into 'Hh Mm'."""
    if min is None:
        return ""

    total = int(min)
    hours = total // 60
    minutes = total % 60

    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"    

    hours = total // 3600
    minutes = (total % 3600) // 60

    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"