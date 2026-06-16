"""Timestamp + time-series normalization helpers (assembler/common.py).

LOCAL_TZ is America/Phoenix, a fixed UTC-7 zone with no DST, so every
conversion in here is deterministic regardless of the machine's clock.
"""

from datetime import datetime, timezone

import pytest

from daystar.assembler import common
from daystar.assembler.common import (
    normalize_daily_hr_block,
    normalize_hr_array,
    normalize_timeseries_array,
    serialize_for_json,
    to_naive_local,
)


# --- to_naive_local --------------------------------------------------------

def test_string_with_phoenix_offset_keeps_wall_time():
    # -07:00 is Phoenix's own offset, so the wall-clock time is preserved.
    assert to_naive_local("2026-02-12T05:08:02-07:00") == datetime(2026, 2, 12, 5, 8, 2)


def test_string_in_utc_is_shifted_back_seven_hours():
    assert to_naive_local("2026-02-12T12:08:02+00:00") == datetime(2026, 2, 12, 5, 8, 2)


def test_aware_datetime_is_converted_to_local():
    aware = datetime(2026, 2, 12, 12, 8, 2, tzinfo=timezone.utc)
    assert to_naive_local(aware) == datetime(2026, 2, 12, 5, 8, 2)


def test_naive_datetime_is_assumed_local_and_unchanged():
    naive = datetime(2026, 2, 12, 5, 8, 2)
    assert to_naive_local(naive) == naive
    assert to_naive_local(naive).tzinfo is None


def test_unix_timestamp_is_interpreted_in_local_zone():
    instant = datetime(2026, 2, 12, 12, 8, 2, tzinfo=timezone.utc)
    assert to_naive_local(instant.timestamp()) == datetime(2026, 2, 12, 5, 8, 2)


def test_result_is_always_naive():
    assert to_naive_local("2026-02-12T05:08:02-07:00").tzinfo is None


# --- normalize_timeseries_array --------------------------------------------

def test_normalize_timeseries_converts_only_the_timestamp():
    arr = {"interval": 5.0, "items": [1, 2, 3], "timestamp": "2026-02-12T12:08:02+00:00"}
    out = normalize_timeseries_array(arr)
    assert out["timestamp"] == datetime(2026, 2, 12, 5, 8, 2)
    assert out["interval"] == 5.0
    assert out["items"] == [1, 2, 3]


def test_normalize_timeseries_passthrough_for_none_and_non_dict():
    assert normalize_timeseries_array(None) is None
    assert normalize_timeseries_array({}) == {}
    assert normalize_timeseries_array("nope") == "nope"


def test_normalize_timeseries_without_timestamp_is_untouched():
    arr = {"interval": 5.0, "items": []}
    assert normalize_timeseries_array(arr) == arr


# --- normalize_hr_array ----------------------------------------------------

def test_normalize_hr_array_dict_is_treated_as_timeseries():
    arr = {"interval": 5.0, "items": [60], "timestamp": "2026-02-12T12:08:02+00:00"}
    out = normalize_hr_array(arr)
    assert out["timestamp"] == datetime(2026, 2, 12, 5, 8, 2)


def test_normalize_hr_array_unix_list_converts_each_element():
    ts = datetime(2026, 2, 12, 12, 8, 2, tzinfo=timezone.utc).timestamp()
    out = normalize_hr_array([ts], is_unix_list=True)
    assert out == [datetime(2026, 2, 12, 5, 8, 2)]


def test_normalize_hr_array_list_without_flag_is_passthrough():
    assert normalize_hr_array([1.0, 2.0]) == [1.0, 2.0]


def test_normalize_hr_array_none_passthrough():
    assert normalize_hr_array(None) is None


# --- normalize_daily_hr_block ----------------------------------------------

def test_normalize_daily_hr_block_none_returns_none():
    assert normalize_daily_hr_block(None) is None


def test_normalize_daily_hr_block_preserves_aggregates_and_converts_samples():
    ts = datetime(2026, 2, 12, 7, 0, 0).timestamp()
    block = {
        "avg_hr": 65.0,
        "min_hr": 50,
        "max_hr": 120,
        "sample_count": 1,
        "samples": [{"timestamp": ts, "bpm": 61}],
    }
    out = normalize_daily_hr_block(block)
    assert out["avg_hr"] == 65.0
    assert out["min_hr"] == 50
    assert out["max_hr"] == 120
    assert out["sample_count"] == 1
    assert len(out["samples"]) == 1
    assert out["samples"][0]["bpm"] == 61
    # Characterizes current behavior: samples use the system-local fromtimestamp.
    assert out["samples"][0]["timestamp"] == datetime.fromtimestamp(ts)


def test_normalize_daily_hr_block_drops_samples_missing_ts_or_bpm():
    ts = datetime(2026, 2, 12, 7, 0, 0).timestamp()
    block = {
        "samples": [
            {"timestamp": ts, "bpm": 61},
            {"timestamp": None, "bpm": 70},
            {"timestamp": ts, "bpm": None},
            {"bpm": 80},
        ]
    }
    out = normalize_daily_hr_block(block)
    assert len(out["samples"]) == 1
    assert out["samples"][0]["bpm"] == 61


# --- serialize_for_json ----------------------------------------------------

def test_serialize_for_json_recurses_and_converts_datetimes():
    from datetime import date

    data = {
        "ts": datetime(2026, 2, 12, 5, 8, 2),
        "d": date(2026, 2, 12),
        "nested": [{"when": datetime(2026, 1, 1, 0, 0, 0)}],
        "val": 42,
        "name": "x",
    }
    out = serialize_for_json(data)
    assert out["ts"] == "2026-02-12T05:08:02"
    assert out["d"] == "2026-02-12"
    assert out["nested"][0]["when"] == "2026-01-01T00:00:00"
    assert out["val"] == 42
    assert out["name"] == "x"


def test_serialize_for_json_passthrough_primitives():
    assert serialize_for_json(42) == 42
    assert serialize_for_json(None) is None
    assert serialize_for_json("s") == "s"


def test_local_tz_is_fixed_utc_minus_seven():
    # Phoenix has no DST; the suite relies on a stable -7h offset.
    offset = common.LOCAL_TZ.utcoffset(datetime(2026, 7, 1))
    assert offset.total_seconds() == -7 * 3600
