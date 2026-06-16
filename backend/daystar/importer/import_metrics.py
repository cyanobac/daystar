#!/usr/bin/env python3
"""
importer/import_metrics.py

Per-source daily-metrics importers:
  - import_oura_metrics  -> oura_metrics
  - import_apple_metrics -> apple_metrics (+ daily_hr_samples)

derived_metrics (the z/mean7/std7 cross-source second pass) is populated by a
later step and is not written here.
"""

import logging

from daystar.importer.metrics_helpers import (
    build_apple_metrics_row,
    build_oura_metrics_row,
    extract_daily_hr_samples,
)

logger = logging.getLogger(__name__)


def _has_values(row):
    """True if the row has at least one non-null value besides the day key."""
    return any(v is not None for k, v in row.items() if k != "day")


def _upsert_row(session, table, row):
    """Upsert a {column: value} row into ``table``, keyed by its day PK."""
    cols = ", ".join(row.keys())
    placeholders = ", ".join(["?"] * len(row))
    updates = ", ".join(f"{k}=VALUES({k})" for k in row.keys() if k != "day")

    sql = f"""
        INSERT INTO {table} ({cols})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {updates}
    """
    session.execute(sql, tuple(row.values()))


def import_oura_metrics(session, day, payload, do_delete=False):
    """Upsert the oura_metrics row (stress, readiness, nightly sleep aggregates)."""
    row = build_oura_metrics_row(day, payload)

    if do_delete:
        logger.debug("deleting existing oura_metrics row for %s", day)
        session.execute("DELETE FROM oura_metrics WHERE day = ?", (day,))

    if not _has_values(row):
        logger.debug("no oura metrics for %s, skipping", day)
        return 0

    _upsert_row(session, "oura_metrics", row)
    logger.debug("upserted oura_metrics row for %s", day)
    return 1


def import_apple_metrics(session, day, payload, do_delete=False):
    """Upsert the apple_metrics row plus raw Apple HR samples."""
    row = build_apple_metrics_row(day, payload)
    samples = extract_daily_hr_samples(payload, day)

    if do_delete:
        logger.debug("deleting existing apple_metrics + daily_hr rows for %s", day)
        session.execute("DELETE FROM apple_metrics WHERE day = ?", (day,))
        session.execute("DELETE FROM daily_hr_samples WHERE day = ?", (day,))

    wrote = 0
    if _has_values(row):
        _upsert_row(session, "apple_metrics", row)
        logger.debug("upserted apple_metrics row for %s", day)
        wrote += 1
    else:
        logger.debug("no apple metrics for %s, skipping", day)

    if samples:
        logger.debug("inserting %d daily HR samples for %s", len(samples), day)
        session.execute_many(
            """
            INSERT INTO daily_hr_samples (day, sample_ts, bpm, source)
            VALUES (?, ?, ?, ?)
            """,
            [(s["day"], s["sample_ts"], int(round(s["bpm"])), s["source"]) for s in samples],
        )
    else:
        logger.debug("no daily HR samples for %s", day)

    return wrote
