"""
core.circadian
"""

from datetime import time, timedelta


def find_circadian_day(start_ts, end_ts):
    """
    Return the circadian day an event belongs to, using a 04:00 cutoff.

    Pass None for the timestamp that is not the reference:
    - Sleep events: pass start_ts=None, end_ts=<wake time>
      The wake time determines the day: if wake >= 04:00 use that calendar day,
      if wake < 04:00 use the previous calendar day.
    - Session/workout events: pass start_ts=<start time>, end_ts=None
      The start time determines the day: if start >= 04:00 use that calendar day,
      if start < 04:00 use the previous calendar day.

    Examples:
        >>> find_circadian_day(None, datetime(2026, 2, 18, 4, 0, 38))
        date(2026, 2, 18)  # sleep waking just after 04:00 -> Feb 18

        >>> find_circadian_day(datetime(2026, 2, 18, 3, 30, 37), None)
        date(2026, 2, 17)  # session starting before 04:00 -> Feb 17
    """
    ref_ts = end_ts if start_ts is None else start_ts
    day = ref_ts.date()
    if ref_ts.time() < time(4, 0):
        day = day - timedelta(days=1)
    return day
