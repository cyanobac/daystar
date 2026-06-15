#!/usr/bin/env python3
"""
importer/import_metrics.py
"""
import logging

from daystar.importer.metrics_helpers import (
    build_oura_metrics_row,
    build_apple_metrics_row,
    extract_daily_hr_samples,
)

logger = logging.getLogger(__name__)


def _has_values(row):
    """True if the row has at least one non-null value besides the day key."""
    return any(v is not None for k, v in row.items() if k != "day")


def _upsert_row(cursor, table, row):
    """Upsert a {column: value} row into ``table``, keyed by its day PK."""
    cols = ", ".join(row.keys())
    placeholders = ", ".join(["?"] * len(row))
    updates = ", ".join(f"{k}=VALUES({k})" for k in row.keys() if k != "day")

    sql = f"""
        INSERT INTO {table} ({cols})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {updates}
    """
    cursor.execute(sql, tuple(row.values()))


def import_daily_metrics(cursor, day, payload, do_delete=False):
    """
    Import per-source daily metrics for one circadian day.

    Writes:
      - oura_metrics      (Oura stress, readiness, nightly sleep aggregates)
      - apple_metrics     (Apple physiology + daily HR aggregates)
      - daily_hr_samples  (raw Apple HR samples)

    derived_metrics (the z/mean7/std7 cross-source second pass) is populated
    by a later step and is not written here.

    Returns the number of metrics rows upserted (0-2).
    """

    logger.debug("daily metrics for %s", day)

    oura_row = build_oura_metrics_row(day, payload)
    apple_row = build_apple_metrics_row(day, payload)

    if do_delete:
        logger.debug("deleting existing metrics rows for %s", day)
        cursor.execute("DELETE FROM oura_metrics WHERE day = ?", (day,))
        cursor.execute("DELETE FROM apple_metrics WHERE day = ?", (day,))
        cursor.execute("DELETE FROM daily_hr_samples WHERE day = ?", (day,))

    wrote = 0

    if _has_values(oura_row):
        _upsert_row(cursor, "oura_metrics", oura_row)
        logger.debug("upserted oura_metrics row for %s", day)
        wrote += 1
    else:
        logger.debug("no oura metrics for %s, skipping", day)

    if _has_values(apple_row):
        _upsert_row(cursor, "apple_metrics", apple_row)
        logger.debug("upserted apple_metrics row for %s", day)
        wrote += 1
    else:
        logger.debug("no apple metrics for %s, skipping", day)

    # Insert raw HR samples
    samples = extract_daily_hr_samples(payload, day)
    if samples:
        logger.debug("inserting %d daily HR samples for %s", len(samples), day)
        cursor.executemany(
            """
            INSERT INTO daily_hr_samples (day, sample_ts, bpm, source)
            VALUES (?, ?, ?, ?)
            """,
            [(s["day"], s["sample_ts"], int(round(s["bpm"])), s["source"]) for s in samples]
        )
    else:
        logger.debug("no daily HR samples for %s", day)

    return wrote
