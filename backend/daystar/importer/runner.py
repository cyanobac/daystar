"""Shared CLI scaffolding for the per-source importers.

A source-specific importer (oura.py, apple.py) provides the list of per-table
import functions and the payload keys to summarize, then calls
:func:`run_importer`, which loops over the assembled per-day JSON files in
``backend/assemblies/<source>/`` and upserts them into the database.
"""

import json
import logging
import os
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from daystar.core.cli_helpers import parse_pipeline_flags, parse_zero_one_two_day_args
from daystar.core.database import transaction
from daystar.core.logging_setup import configure_logging
from daystar.core.paths import assemblies_dir

logger = logging.getLogger(__name__)


def _day_paths(start_day, end_day, base_dir: str) -> list[str]:
    paths = []
    day = start_day
    while day <= end_day:
        paths.append(os.path.join(base_dir, f"day_{day.isoformat()}.json"))
        day += timedelta(days=1)
    return paths


def _parse_day(payload) -> datetime.date:
    try:
        return datetime.strptime(payload["day"], "%Y-%m-%d").date()
    except Exception:
        logger.error("payload missing valid 'day' field")
        sys.exit(1)


def _summary_parts(payload, keys: Sequence[str]) -> str:
    parts = []
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            parts.append(f"{len(value)} {key}")
        else:
            parts.append(f"{'has' if value else 'no'} {key}")
    return ", ".join(parts)


def run_importer(
    argv,
    *,
    source: str,
    import_fns: Sequence[Callable],
    summary_keys: Sequence[str],
    usage: str,
) -> None:
    """Drive a per-source importer CLI.

    Each function in ``import_fns`` is called as
    ``fn(session, day, payload, do_delete=...)`` for every assembled day file.
    The whole run shares one pooled connection; each day is committed
    independently (so a later day failing leaves earlier days durable).
    """
    if "--help" in argv or "-h" in argv:
        print(usage)
        return

    flags, positional = parse_pipeline_flags(argv)
    configure_logging(flags["verbose"])

    if len(positional) > 3:
        print(usage, file=sys.stderr)
        sys.exit(1)

    start_arg = positional[0] if len(positional) >= 1 else None
    end_arg = positional[1] if len(positional) >= 2 else None
    base_dir = positional[2] if len(positional) == 3 else assemblies_dir(source)

    do_delete = flags["force"]
    logger.debug("force mode: %s", "ON" if do_delete else "OFF")

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, "START", "END")
    except ValueError as e:
        logger.error("%s", e)
        sys.exit(1)

    json_paths = _day_paths(start_day, end_day, base_dir)
    summary_rows = []

    with transaction() as session:
        for json_path in json_paths:
            if not os.path.exists(json_path):
                logger.error("file not found: %s", json_path)
                continue

            with open(json_path) as f:
                payload = json.load(f)

            day = _parse_day(payload)

            if flags["summary"]:
                summary_rows.append((day, _summary_parts(payload, summary_keys)))

            if flags["dry_run"]:
                print(f"[dry-run] would import {json_path} -> day {day}")
                continue

            for import_fn in import_fns:
                import_fn(session, day, payload, do_delete=do_delete)
            # Commit each day independently so a later failure leaves earlier
            # days durable (matches the pre-pool behavior).
            session.commit()

            logger.info("imported %s from %s", day, json_path)

    if flags["summary"]:
        print("\n=== Summary ===")
        for day, parts in summary_rows:
            print(f"  {day}: {parts}")
