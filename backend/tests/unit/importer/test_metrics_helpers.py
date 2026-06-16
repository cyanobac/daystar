"""Pure extraction/aggregation helpers (importer/metrics_helpers.py).

These build the per-source daily-metrics rows and the daily_hr_samples rows.
No SQL, no DB — just dict shaping, timestamp parsing, and circadian bucketing.
"""

from datetime import UTC, date, datetime

import pytest

from daystar.importer.metrics_helpers import (
    build_apple_metrics_row,
    build_oura_metrics_row,
    extract_apple_context,
    extract_apple_daily_hr,
    extract_daily_hr_samples,
    extract_oura_readiness,
    extract_oura_stress,
    extract_sleep_aggregates,
    parse_any_timestamp,
)

# --- Oura extractors -------------------------------------------------------


def test_extract_oura_stress_pulls_named_fields():
    payload = {
        "metrics": {"stress_high": 100, "recovery_high": 200, "sr_summary": "balanced", "other": 1}
    }
    assert extract_oura_stress(payload) == {
        "stress_high": 100,
        "recovery_high": 200,
        "sr_summary": "balanced",
    }


def test_extract_oura_stress_missing_block_yields_nulls():
    assert extract_oura_stress({}) == {
        "stress_high": None,
        "recovery_high": None,
        "sr_summary": None,
    }


def test_extract_oura_readiness_maps_resting_hr_score_key():
    # The DB column is resting_hr_score; the API field is resting_heart_rate_score.
    payload = {"readiness": {"readiness_score": 80, "resting_heart_rate_score": 95}}
    out = extract_oura_readiness(payload)
    assert out["readiness_score"] == 80
    assert out["resting_hr_score"] == 95


def test_extract_sleep_aggregates_picks_longest_period_as_main():
    payload = {
        "sleep": [
            {"sleep_duration": 1200, "efficiency": 50, "avg_hr": 70},  # nap
            {"sleep_duration": 25200, "efficiency": 90, "avg_hr": 55},  # main night
        ]
    }
    out = extract_sleep_aggregates(payload)
    assert out["nightly_sleep_duration"] == 25200
    assert out["nightly_efficiency"] == 90
    assert out["nightly_avg_hr"] == 55


def test_extract_sleep_aggregates_empty_list_is_empty_dict():
    assert extract_sleep_aggregates({"sleep": []}) == {}
    assert extract_sleep_aggregates({}) == {}


def test_extract_sleep_aggregates_tolerates_missing_durations():
    # max() must not crash when sleep_duration is None.
    payload = {"sleep": [{"efficiency": 88}, {"sleep_duration": None, "efficiency": 77}]}
    out = extract_sleep_aggregates(payload)
    assert "nightly_efficiency" in out


# --- Apple extractors ------------------------------------------------------


def test_extract_apple_context_pulls_physiology():
    payload = {"context": {"apple_resting_hr": 52.0, "apple_vo2max": 48.5}}
    out = extract_apple_context(payload)
    assert out["apple_resting_hr"] == 52.0
    assert out["apple_vo2max"] == 48.5
    assert out["apple_hrv_sdnn"] is None


def test_extract_apple_daily_hr_pulls_aggregates():
    payload = {"daily_hr": {"avg_hr": 67.5, "min_hr": 48, "max_hr": 150, "sample_count": 288}}
    out = extract_apple_daily_hr(payload)
    assert out == {
        "daily_avg_hr": 67.5,
        "daily_min_hr": 48,
        "daily_max_hr": 150,
        "daily_hr_sample_count": 288,
    }


# --- Row builders ----------------------------------------------------------


def test_build_oura_metrics_row_includes_day_and_merged_sections():
    day = date(2026, 2, 27)
    payload = {
        "metrics": {"stress_high": 100},
        "readiness": {"readiness_score": 80},
        "sleep": [{"sleep_duration": 25200, "efficiency": 90}],
    }
    row = build_oura_metrics_row(day, payload)
    assert row["day"] == day
    assert row["stress_high"] == 100
    assert row["readiness_score"] == 80
    assert row["nightly_sleep_duration"] == 25200


def test_build_apple_metrics_row_includes_day_and_merged_sections():
    day = date(2026, 2, 27)
    payload = {
        "context": {"apple_resting_hr": 52.0},
        "daily_hr": {"avg_hr": 67.5, "sample_count": 288},
    }
    row = build_apple_metrics_row(day, payload)
    assert row["day"] == day
    assert row["apple_resting_hr"] == 52.0
    assert row["daily_avg_hr"] == 67.5
    assert row["daily_hr_sample_count"] == 288


# --- parse_any_timestamp ---------------------------------------------------


def test_parse_any_timestamp_datetime_passthrough():
    dt = datetime(2026, 2, 12, 5, 8, 2)
    assert parse_any_timestamp(dt) is dt


def test_parse_any_timestamp_iso_string():
    assert parse_any_timestamp("2026-02-12T05:08:02") == datetime(2026, 2, 12, 5, 8, 2)


def test_parse_any_timestamp_handles_trailing_z_as_utc():
    # On Python 3.12 fromisoformat parses "Z" directly into an aware UTC dt;
    # the manual Z-stripping fallback below it never runs.

    assert parse_any_timestamp("2026-02-12T05:08:02Z") == datetime(2026, 2, 12, 5, 8, 2, tzinfo=UTC)


def test_parse_any_timestamp_keeps_fractional_and_offset():
    # fromisoformat also accepts fractional seconds + offset directly.
    out = parse_any_timestamp("2026-02-12T05:08:02.123456+09:00")
    assert out.replace(tzinfo=None) == datetime(2026, 2, 12, 5, 8, 2, 123456)
    assert out.utcoffset().total_seconds() == 9 * 3600


def test_parse_any_timestamp_unix_float():
    ts = datetime(2026, 2, 12, 5, 8, 2).timestamp()
    assert parse_any_timestamp(ts) == datetime.fromtimestamp(ts)


def test_parse_any_timestamp_rejects_garbage():
    with pytest.raises(ValueError):
        parse_any_timestamp("not-a-timestamp")


# --- extract_daily_hr_samples (circadian bucketing) ------------------------


def test_extract_daily_hr_samples_assigns_circadian_day_and_rounds_bpm():
    payload = {
        "daily_hr": {
            "samples": [
                # 02:30 is before the 04:00 cutoff -> previous circadian day.
                {"timestamp": "2026-02-27T02:30:00", "bpm": 60.4},
                # 09:00 -> same circadian day.
                {"timestamp": "2026-02-27T09:00:00", "bpm": 72.6},
            ]
        }
    }
    rows = extract_daily_hr_samples(payload, date(2026, 2, 27))
    assert [r["day"] for r in rows] == [date(2026, 2, 26), date(2026, 2, 27)]
    assert [r["bpm"] for r in rows] == [60, 73]
    assert all(r["source"] == "apple_daily" for r in rows)
    assert rows[0]["sample_ts"] == datetime(2026, 2, 27, 2, 30, 0)


def test_extract_daily_hr_samples_skips_incomplete_samples():
    payload = {
        "daily_hr": {
            "samples": [
                {"timestamp": "2026-02-27T09:00:00", "bpm": 70},
                {"timestamp": None, "bpm": 70},
                {"timestamp": "2026-02-27T09:00:00", "bpm": None},
            ]
        }
    }
    rows = extract_daily_hr_samples(payload, date(2026, 2, 27))
    assert len(rows) == 1


def test_extract_daily_hr_samples_no_block_is_empty():
    assert extract_daily_hr_samples({}, date(2026, 2, 27)) == []


def test_extract_daily_hr_samples_accepts_datetime_timestamps():
    payload = {"daily_hr": {"samples": [{"timestamp": datetime(2026, 2, 27, 9, 0), "bpm": 70}]}}
    rows = extract_daily_hr_samples(payload, date(2026, 2, 27))
    assert rows[0]["sample_ts"] == datetime(2026, 2, 27, 9, 0)
    assert rows[0]["day"] == date(2026, 2, 27)
