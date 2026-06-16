"""The 04:00->04:00 circadian-day rule (core/circadian.py).

Sleep is keyed by wake time, sessions/workouts by start time, and anything
before 04:00 belongs to the previous calendar day.
"""

from datetime import date, datetime

import pytest

from daystar.core.circadian import find_circadian_day


@pytest.mark.parametrize(
    "wake, expected",
    [
        (datetime(2026, 2, 18, 4, 0, 0), date(2026, 2, 18)),  # exactly 04:00 -> same day
        (datetime(2026, 2, 18, 4, 0, 38), date(2026, 2, 18)),  # just after 04:00 -> same day
        (datetime(2026, 2, 18, 3, 59, 59), date(2026, 2, 17)),  # just before 04:00 -> prev day
        (datetime(2026, 2, 18, 0, 1, 0), date(2026, 2, 17)),  # just after midnight -> prev day
        (datetime(2026, 2, 18, 23, 59, 0), date(2026, 2, 18)),  # late evening -> same day
    ],
)
def test_sleep_keyed_by_wake_time(wake, expected):
    # Sleep passes start_ts=None; the wake (end) time decides the day.
    assert find_circadian_day(None, wake) == expected


@pytest.mark.parametrize(
    "start, expected",
    [
        (datetime(2026, 2, 18, 9, 0, 0), date(2026, 2, 18)),
        (datetime(2026, 2, 18, 4, 0, 0), date(2026, 2, 18)),  # 04:00 boundary -> same day
        (datetime(2026, 2, 18, 3, 30, 37), date(2026, 2, 17)),  # pre-dawn -> prev day
    ],
)
def test_session_keyed_by_start_time(start, expected):
    # Sessions/workouts pass end_ts=None; the start time decides the day.
    assert find_circadian_day(start, None) == expected


def test_start_time_is_reference_when_both_present():
    # When start_ts is given it is the reference, regardless of end_ts.
    start = datetime(2026, 2, 18, 9, 0)
    end = datetime(2026, 2, 19, 1, 0)
    assert find_circadian_day(start, end) == date(2026, 2, 18)
