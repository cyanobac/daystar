"""Golden assembler tests for the Apple fetch layer (assembler/fetch_apple.py).

Backed by a real Apple Health export (``tests/fixtures/apple/
workouts_2025-03-25.json``) with one walking workout and a full day of HR
samples. These run fully offline — fetch_apple reads local JSON, no network.
"""

from datetime import date, datetime

import pytest

from daystar.assembler.fetch_apple import (
    fetch_daily_hr,
    fetch_workouts_auto,
    iter_workout_wrappers,
    normalize_workout_record,
)
from tests.conftest import FIXTURES

APPLE_FILE = str(FIXTURES / "apple" / "workouts_2025-03-25.json")
DAY = date(2025, 3, 25)


def test_fetch_workouts_assigns_walk_to_its_circadian_day():
    result = fetch_workouts_auto(DAY, DAY, APPLE_FILE)

    assert set(result) == {"2025-03-25"}
    workouts = result["2025-03-25"]
    assert len(workouts) == 1

    walk = workouts[0]
    assert walk["workout_type"] == "walking"
    assert walk["start_ts"] == datetime(2025, 3, 25, 9, 55, 31, 469210)
    assert walk["end_ts"] == datetime(2025, 3, 25, 10, 25, 49, 81322)
    assert walk["distance_mi"] == pytest.approx(1.6287, abs=1e-3)
    assert walk["energy"] == pytest.approx(129.04, abs=1e-2)


def test_normalize_workout_record_carries_context_and_hr():
    import json

    raw = json.loads(open(APPLE_FILE).read())
    [wrapper] = list(iter_workout_wrappers(raw))

    record = normalize_workout_record(wrapper, "2025-03-25")
    # Apple physiology context travels with the workout record.
    assert set(record["context"]) >= {"restingHR", "hrvSDNN", "vo2Max"}
    # The workout's own HR array is normalized but kept (list-of-unix style).
    assert record["hr"] is not None


def test_fetch_daily_hr_returns_block_for_day():
    result = fetch_daily_hr(DAY, DAY, APPLE_FILE)

    assert set(result) == {"2025-03-25"}
    block = result["2025-03-25"]
    assert block["avg_hr"] == pytest.approx(70.74, abs=1e-2)
    assert block["min_hr"] == 55
    assert block["max_hr"] == 108
    assert block["sample_count"] == 524
    assert len(block["samples"]) == 524


def test_fetch_daily_hr_out_of_range_is_empty():
    # The file's day is 2025-03-25; asking for a different day yields nothing.
    result = fetch_daily_hr(date(2025, 3, 26), date(2025, 3, 26), APPLE_FILE)
    assert result == {}
