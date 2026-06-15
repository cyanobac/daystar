#!/usr/bin/env python3
"""
importer/import_metrics.py
"""
import logging

from daystar.importer.metrics_helpers import build_daily_metrics_row, extract_daily_hr_samples

logger = logging.getLogger(__name__)


def import_daily_metrics(cursor, day, payload, do_delete=False):
    """
    Import the full daily physiology snapshot for a given calendar day.

    This merges:
      - Oura daily stress        (payload["metrics"])
      - Oura readiness           (payload["readiness"])
      - Oura nightly aggregates  (payload["sleep"])
      - Apple physiology         (payload["context"])

    Produces one row in daily_metrics.
    """

    logger.debug("daily metrics for %s", day)

    # Build the canonical row dict
    row = build_daily_metrics_row(day, payload)

    # If everything is empty, skip
    non_day_values = [v for k, v in row.items() if k != "day"]
    if all(v is None for v in non_day_values):
        logger.debug("no metrics/readiness/sleep/context/daily_hr for %s, skipping", day)
        return 0

    # Optional delete
    if do_delete:
        logger.debug("deleting existing metrics row for %s", day)
        cursor.execute("DELETE FROM daily_metrics WHERE day = ?", (day,))
        cursor.execute("DELETE FROM daily_hr_samples WHERE day = ?", (day,))

    # Build dynamic SQL
    cols = ", ".join(row.keys())
    placeholders = ", ".join(["?"] * len(row))
    updates = ", ".join([f"{k}=VALUES({k})" for k in row.keys() if k != "day"])

    sql = f"""
        INSERT INTO daily_metrics ({cols})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {updates}
    """

    # Execute
    cursor.execute(sql, tuple(row.values()))
    logger.debug("upserted daily_metrics row for %s", day)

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

    return 1

