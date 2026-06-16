"""Golden assembler tests for the Oura fetch layer (assembler/fetch_oura.py).

Backed by raw Oura API responses captured for the 2026-06-04 circadian day
(``tests/fixtures/oura/``). That day is a deliberately rich sample:

- an overnight ``long_sleep`` waking 06-04 07:27 -> circadian day 06-04,
- a daytime ``rest`` (nap) and a cross-midnight evening ``sleep`` waking
  06-04 00:13 -> both keyed *back* to 06-03 because sleep is keyed by **wake**
  time and waking before 04:00 belongs to the previous circadian day,
- a ``long_sleep`` waking 06-05 10:12 that lands on the end+1 crossover day.

The fake ``fetch_oura_range`` ignores its date args and always returns the full
captured set, so these tests exercise the real circadian bucketing + range
filtering inside ``fetch_sleep`` / ``fetch_sessions``.
"""

from datetime import date, datetime

import pytest

from daystar.assembler import fetch_oura
from daystar.assembler.fetch_oura import build_phase_series
from tests.conftest import load_fixture

# Stable record ids from the captured fixture.
OVERNIGHT_0604 = "ab492af1-dc49-462d-ba12-8dca5b816408"   # long_sleep, wakes 06-04 07:27
CROSSOVER_0605 = "f5f63000-5293-4238-8c00-43dc01bee209"   # long_sleep, wakes 06-05 10:12
PRIOR_OVERNIGHT = "1b5181a1-d19c-468c-9e47-f990f1a04882"  # long_sleep, wakes 06-03 06:10
NAP_0603 = "e36bf57f-1ad3-4068-aec9-7d957769e2f6"         # rest, 06-03 11:39-12:09
EVENING_WAKES_AFTER_MIDNIGHT = "dfeb22ed-affd-4bb0-a12a-56b439e5fd3e"  # sleep, wakes 06-04 00:13
MEDITATION_0604 = "4fe59d1c-bc6d-4f61-aba8-0b7935369bf5"


@pytest.fixture
def patch_oura_range(monkeypatch):
    """Route fetch_oura_range to the captured fixture for each endpoint."""
    fixtures = {
        "sleep": load_fixture("oura", "sleep.json"),
        "session": load_fixture("oura", "session.json"),
        "daily_readiness": load_fixture("oura", "daily_readiness.json"),
        "daily_stress": load_fixture("oura", "daily_stress.json"),
    }

    def fake(endpoint, start_day, end_day):
        return fixtures[endpoint]

    monkeypatch.setattr(fetch_oura, "fetch_oura_range", fake)
    return fixtures


def _ids(records):
    return {r["period_id"] for r in records}


def test_fetch_sleep_buckets_by_wake_time(patch_oura_range):
    result = fetch_oura.fetch_sleep(date(2026, 6, 3), date(2026, 6, 4))

    # start..end + 1 crossover day.
    assert set(result) == {"2026-06-03", "2026-06-04", "2026-06-05"}

    # The overnight that wakes the morning of 06-04 lands on 06-04.
    assert _ids(result["2026-06-04"]) == {OVERNIGHT_0604}

    # The long_sleep waking 06-05 lands on the end+1 crossover day.
    assert _ids(result["2026-06-05"]) == {CROSSOVER_0605}

    # Both the daytime nap and the evening sleep that wakes at 00:13 (before
    # 04:00) key back to 06-03 alongside that night's main sleep.
    assert _ids(result["2026-06-03"]) == {PRIOR_OVERNIGHT, NAP_0603, EVENING_WAKES_AFTER_MIDNIGHT}


def test_fetch_sleep_normalizes_overnight_record_fields(patch_oura_range):
    result = fetch_oura.fetch_sleep(date(2026, 6, 4), date(2026, 6, 4))

    [overnight] = result["2026-06-04"]
    assert overnight["period_id"] == OVERNIGHT_0604
    assert overnight["session_type"] == "long_sleep"
    assert overnight["start_ts"] == datetime(2026, 6, 4, 2, 10, 57)
    assert overnight["end_ts"] == datetime(2026, 6, 4, 7, 27, 30)
    assert overnight["sleep_duration"] == 14790
    assert overnight["efficiency"] == 78
    # Time-series timestamps are normalized to naive local datetimes.
    if overnight["hr"]:
        assert isinstance(overnight["hr"]["timestamp"], datetime)
        assert overnight["hr"]["timestamp"].tzinfo is None
    # Hypnogram + motion are timestamped series, 30s resolution preferred,
    # items parsed to stage/intensity ints anchored at bedtime_start.
    for series in (overnight["hypnogram"], overnight["motion"]):
        assert series["interval"] == 30.0
        assert len(series["items"]) == 634
        assert series["timestamp"] == datetime(2026, 6, 4, 2, 10, 57)
        assert set(series["items"]) <= {1, 2, 3, 4}


def test_build_phase_series_prefers_30s_and_parses_ints():
    start = datetime(2026, 6, 4, 2, 10, 57)
    series = build_phase_series("4123", "42", start)  # both present -> 30s wins
    assert series == {"interval": 30.0, "items": [4, 1, 2, 3], "timestamp": start}


def test_build_phase_series_falls_back_to_5min():
    start = datetime(2026, 6, 4, 2, 10, 57)
    series = build_phase_series(None, "421", start)
    assert series["interval"] == 300.0
    assert series["items"] == [4, 2, 1]


def test_build_phase_series_none_when_absent():
    assert build_phase_series(None, None, datetime(2026, 6, 4, 2, 10, 57)) is None


def test_build_phase_series_non_digit_becomes_none():
    series = build_phase_series("4x2", None, datetime(2026, 6, 4, 2, 10, 57))
    assert series["items"] == [4, None, 2]


def test_fetch_sleep_single_day_excludes_prior_circadian_day(patch_oura_range):
    result = fetch_oura.fetch_sleep(date(2026, 6, 4), date(2026, 6, 4))

    assert set(result) == {"2026-06-04", "2026-06-05"}
    assert _ids(result["2026-06-04"]) == {OVERNIGHT_0604}
    assert _ids(result["2026-06-05"]) == {CROSSOVER_0605}


def test_fetch_sessions_buckets_by_start_time(patch_oura_range):
    result = fetch_oura.fetch_sessions(date(2026, 6, 4), date(2026, 6, 4))

    ids_0604 = {r["session_id"] for r in result["2026-06-04"]}
    assert ids_0604 == {MEDITATION_0604}

    [med] = result["2026-06-04"]
    assert med["session_type"] == "meditation"
    assert med["start_ts"] == datetime(2026, 6, 4, 6, 57, 43, 55000)


def test_fetch_daily_metrics_shape(patch_oura_range):
    result = fetch_oura.fetch_daily_metrics(date(2026, 6, 4), date(2026, 6, 4))

    assert result["2026-06-04"] is not None
    assert set(result["2026-06-04"]) == {"stress_high", "recovery_high", "sr_summary"}


def test_fetch_daily_readiness_shape(patch_oura_range):
    result = fetch_oura.fetch_daily_readiness(date(2026, 6, 4), date(2026, 6, 4))

    row = result["2026-06-04"]
    assert row is not None
    assert "readiness_score" in row
    assert "hrv_balance" in row
    assert "resting_heart_rate_score" in row
