#!/usr/bin/env python3
"""
Stress importer — loads OCR'd Oura "Daytime Stress" zone CSVs into stress_samples.

The 15-minute stress zones are not exposed by the Oura API, so they are scraped
from app screenshots into backend/stresscharts/stress_zones_YYYY-MM-DD.csv
(columns: ``timestamp,zone``). This is the 3rd data source, imported ad-hoc and
asynchronously from Oura/Apple.

A single chart spans the 04:00 circadian boundary, so each point is bucketed to
its own circadian day by ``sample_ts`` (see core/circadian). Rows are upserted on
``sample_ts`` with last-wins on the zone, so re-importing is additive and never
wipes a circadian day that is assembled from two overlapping charts. ``--force``
is therefore a no-op for stress (the upsert is always idempotent).

Usage:
    python -m daystar.importer.stress [--summary] [--dry-run] [--verbose] [START [END [DIR]]]

With no dates it defaults to today; END is inclusive. The positional DIR
overrides backend/stresscharts/. Files are looked up by chart date
(stress_zones_<DATE>.csv); a missing file for a date is skipped.
"""

import csv
import logging
import os
import sys
from datetime import datetime, timedelta

from daystar.core.circadian import find_circadian_day
from daystar.core.cli_helpers import parse_pipeline_flags, parse_zero_one_two_day_args
from daystar.core.database import get_connection
from daystar.core.logging_setup import configure_logging
from daystar.core.paths import stresscharts_dir

logger = logging.getLogger(__name__)

DEFAULT_SOURCE = "oura_screenshot"
VALID_ZONES = {"stressed", "engaged", "relaxed", "restored"}
_TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def csv_path_for_day(day, base_dir: str) -> str:
    """Absolute path to the stress CSV named for a chart date."""
    return os.path.join(base_dir, f"stress_zones_{day.isoformat()}.csv")


def parse_stress_csv(path: str) -> list[dict]:
    """Read a stress CSV into bucketed sample dicts.

    Returns a list of ``{"day", "sample_ts", "zone"}`` where ``day`` is the
    circadian day (04:00 rule) of each point's timestamp. Unknown zones and
    unparseable timestamps are skipped with a warning.
    """
    samples = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for lineno, row in enumerate(reader, start=2):  # header is line 1
            raw_ts = (row.get("timestamp") or "").strip()
            zone = (row.get("zone") or "").strip().lower()

            if not raw_ts or not zone:
                continue

            try:
                sample_ts = datetime.strptime(raw_ts, _TS_FORMAT)
            except ValueError:
                logger.warning("%s:%d skipping unparseable timestamp %r", path, lineno, raw_ts)
                continue

            if zone not in VALID_ZONES:
                logger.warning("%s:%d skipping unknown zone %r", path, lineno, zone)
                continue

            # Stress points are keyed by their own time, so pass end_ts=None.
            samples.append(
                {
                    "day": find_circadian_day(sample_ts, None),
                    "sample_ts": sample_ts,
                    "zone": zone,
                }
            )

    return samples


def upsert_stress_samples(cursor, samples, source: str = DEFAULT_SOURCE) -> int:
    """Upsert bucketed stress samples, last-wins on the zone by ``sample_ts``.

    Additive across files: a circadian day assembled from two overlapping charts
    is never wiped. Re-importing a corrected chart overwrites those timestamps'
    zones. Returns the number of samples written.
    """
    if not samples:
        return 0

    cursor.executemany(
        """
        INSERT INTO stress_samples (day, sample_ts, zone, source)
        VALUES (?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            day = VALUES(day),
            zone = VALUES(zone),
            source = VALUES(source)
        """,
        [(s["day"], s["sample_ts"], s["zone"], source) for s in samples],
    )
    return len(samples)


def _days_touched(samples) -> list:
    return sorted({s["day"] for s in samples})


def main():
    argv = sys.argv[1:]
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return

    flags, positional = parse_pipeline_flags(argv)
    configure_logging(flags["verbose"])

    if len(positional) > 3:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    if flags["force"]:
        logger.debug("--force is a no-op for stress import (upsert is always last-wins)")

    start_arg = positional[0] if len(positional) >= 1 else None
    end_arg = positional[1] if len(positional) >= 2 else None
    base_dir = positional[2] if len(positional) == 3 else stresscharts_dir()

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, "START", "END")
    except ValueError as e:
        logger.error("%s", e)
        sys.exit(1)

    summary_rows = []

    with get_connection() as conn:
        cursor = conn.cursor()

        day = start_day
        while day <= end_day:
            path = csv_path_for_day(day, base_dir)
            day += timedelta(days=1)

            if not os.path.exists(path):
                logger.debug("no stress CSV for %s (%s)", path, "skipping")
                continue

            samples = parse_stress_csv(path)
            touched = _days_touched(samples)

            if flags["summary"]:
                summary_rows.append((os.path.basename(path), len(samples), touched))

            if flags["dry_run"]:
                print(
                    f"[dry-run] {path}: {len(samples)} samples -> days {[d.isoformat() for d in touched]}"
                )
                continue

            written = upsert_stress_samples(cursor, samples)
            conn.commit()
            logger.info(
                "imported %d stress samples from %s across days %s",
                written,
                path,
                [d.isoformat() for d in touched],
            )

    if flags["summary"]:
        print("\n=== Summary ===")
        for filename, count, touched in summary_rows:
            print(f"  {filename}: {count} samples -> {[d.isoformat() for d in touched]}")


if __name__ == "__main__":
    main()
