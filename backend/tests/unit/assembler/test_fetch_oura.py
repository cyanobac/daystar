"""fetch_oura circadian assignment and the end+1 crossover day.

Regression coverage for the off-by-one fixed in Phase 2: the results dict must
include the ``end_day + 1`` crossover key that the range guard admits, so a
sleep waking the morning after the requested range lands there instead of
raising KeyError.
"""

from datetime import date

from daystar.assembler import fetch_oura


def _sleep_record(record_id, bedtime_start, bedtime_end, day):
    return {
        "id": record_id,
        "bedtime_start": bedtime_start,
        "bedtime_end": bedtime_end,
        "day": day,
    }


def test_fetch_sleep_keeps_crossover_day_record(monkeypatch):
    start = end = date(2026, 2, 18)
    records = [
        # Wakes the morning of the 18th -> circadian day 2026-02-18 (in range).
        _sleep_record("in-range", "2026-02-17T23:00:00", "2026-02-18T07:00:00", "2026-02-18"),
        # Wakes the morning of the 19th -> circadian day 2026-02-19 (= end + 1).
        _sleep_record("crossover", "2026-02-19T00:30:00", "2026-02-19T07:30:00", "2026-02-19"),
    ]
    monkeypatch.setattr(fetch_oura, "fetch_oura_range", lambda *a, **k: {"data": records})

    result = fetch_oura.fetch_sleep(start, end)

    assert "2026-02-19" in result  # crossover key exists (no KeyError on append)
    assert [r["period_id"] for r in result["2026-02-19"]] == ["crossover"]
    assert [r["period_id"] for r in result["2026-02-18"]] == ["in-range"]


def test_fetch_sleep_result_keys_span_start_through_crossover(monkeypatch):
    start, end = date(2026, 2, 18), date(2026, 2, 20)
    monkeypatch.setattr(fetch_oura, "fetch_oura_range", lambda *a, **k: {"data": []})

    result = fetch_oura.fetch_sleep(start, end)

    assert set(result) == {"2026-02-18", "2026-02-19", "2026-02-20", "2026-02-21"}


def test_fetch_sessions_keeps_crossover_day_record(monkeypatch):
    start = end = date(2026, 2, 18)
    records = [
        {
            "id": "late-session",
            "start_datetime": "2026-02-19T05:00:00",  # starts after 04:00 on end + 1
            "end_datetime": "2026-02-19T05:20:00",
            "type": "meditation",
        }
    ]
    monkeypatch.setattr(fetch_oura, "fetch_oura_range", lambda *a, **k: {"data": records})

    result = fetch_oura.fetch_sessions(start, end)

    assert "2026-02-19" in result
    assert [r["session_id"] for r in result["2026-02-19"]] == ["late-session"]
