"""CSV parsing + circadian bucketing for the stress importer (importer/stress.py).

Pure, offline coverage of parse_stress_csv: the 04:00 boundary split (one chart
feeds two circadian days), zone/timestamp validation, and that duplicate
timestamps are left for the DB upsert to dedup (parse keeps them all).
"""

from datetime import date, datetime

from daystar.importer.stress import csv_path_for_day, parse_stress_csv

CSV_HEADER = "timestamp,zone\n"


def _write_csv(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(CSV_HEADER + body)
    return str(path)


def test_parse_buckets_across_the_0400_boundary(tmp_path):
    # A chart that runs from the afternoon of 02-19 into the early hours of 02-20.
    path = _write_csv(
        tmp_path,
        "stress_zones_2026-02-19.csv",
        "\n".join(
            [
                "2026-02-19 14:00:00,engaged",
                "2026-02-20 03:45:00,relaxed",  # before 04:00 -> circadian day 02-19
                "2026-02-20 04:00:00,restored",  # 04:00 -> circadian day 02-20
                "2026-02-20 04:30:00,relaxed",  # circadian day 02-20
            ]
        ),
    )

    samples = parse_stress_csv(path)

    assert [s["day"] for s in samples] == [
        date(2026, 2, 19),
        date(2026, 2, 19),
        date(2026, 2, 20),
        date(2026, 2, 20),
    ]
    assert samples[0]["sample_ts"] == datetime(2026, 2, 19, 14, 0)
    assert samples[2]["zone"] == "restored"


def test_parse_skips_invalid_zone_and_timestamp(tmp_path):
    path = _write_csv(
        tmp_path,
        "stress_zones_2026-02-19.csv",
        "\n".join(
            [
                "2026-02-19 14:00:00,engaged",
                "2026-02-19 14:15:00,boguszone",  # unknown zone -> skipped
                "not-a-timestamp,relaxed",  # unparseable -> skipped
                "2026-02-19 14:30:00,",  # missing zone -> skipped
                ",relaxed",  # missing ts -> skipped
                "2026-02-19 14:45:00,RESTORED",  # case-insensitive zone -> kept
            ]
        ),
    )

    samples = parse_stress_csv(path)

    assert [s["zone"] for s in samples] == ["engaged", "restored"]
    assert [s["sample_ts"].hour * 60 + s["sample_ts"].minute for s in samples] == [840, 885]


def test_parse_keeps_duplicate_timestamps(tmp_path):
    # Parse does not dedup; the DB upsert (UNIQUE sample_ts, last-wins) does.
    path = _write_csv(
        tmp_path,
        "stress_zones_2026-02-19.csv",
        "\n".join(
            [
                "2026-02-19 22:45:00,relaxed",
                "2026-02-19 22:45:00,engaged",
            ]
        ),
    )

    samples = parse_stress_csv(path)
    assert len(samples) == 2
    assert [s["zone"] for s in samples] == ["relaxed", "engaged"]


def test_csv_path_for_day():
    assert csv_path_for_day(date(2026, 2, 19), "/charts").endswith(
        "/charts/stress_zones_2026-02-19.csv"
    )
