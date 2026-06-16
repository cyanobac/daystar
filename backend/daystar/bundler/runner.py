"""Shared CLI scaffolding for the bundle builder."""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Callable

from daystar.assembler.common import serialize_for_json
from daystar.bundler.types import BundleMap
from daystar.core.cli_helpers import parse_pipeline_flags, parse_zero_one_two_day_args
from daystar.core.logging_setup import configure_logging
from daystar.core.paths import bundles_dir

logger = logging.getLogger(__name__)


def _summary_parts(bundle: dict) -> str:
    sleep_summary = bundle["summary"]["sleep"]
    physiology = bundle["summary"]["physiology"]
    return ", ".join(
        [
            f"{len(bundle['sleep']['all'])} sleep periods",
            f"{len(bundle['sessions'])} sessions",
            f"{len(bundle['workouts'])} workouts",
            f"{len(bundle['meals'])} meals",
            f"{len(bundle['coffee'])} coffee",
            f"{physiology['daily_hr_sample_count']} HR samples",
            f"primary sleep {sleep_summary['primary_minutes']} min"
            if sleep_summary["primary_minutes"] is not None
            else "no primary sleep",
        ]
    )


def print_summary(day_bundles: BundleMap) -> None:
    print("\n=== Summary ===")
    for day_str, bundle in sorted(day_bundles.items()):
        print(f"  {day_str}: {_summary_parts(bundle)}")


def print_dry_run(day_bundles: BundleMap, output_dir: str) -> None:
    print("\n=== Dry Run - No Files Written ===")
    print(f"Output directory: {output_dir}\n")
    for day_str, bundle in sorted(day_bundles.items()):
        out_path = os.path.join(output_dir, f"bundle_{day_str}.json")
        size = len(json.dumps(serialize_for_json(bundle)))
        print(f"  {day_str}: {_summary_parts(bundle)}")
        print(f"    would write {out_path} ({size:,} bytes)\n")


def write_bundles(day_bundles: BundleMap, output_dir: str, force: bool = False) -> None:
    os.makedirs(output_dir, exist_ok=True)
    for day_str, bundle in sorted(day_bundles.items()):
        out_path = os.path.join(output_dir, f"bundle_{day_str}.json")
        if os.path.exists(out_path) and not force:
            logger.info("skipping existing file: %s (use --force to overwrite)", out_path)
            continue
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(serialize_for_json(bundle), handle, indent=2, ensure_ascii=False)
        logger.info("wrote %s", out_path)


def run_bundler(
    argv,
    *,
    build_fn: Callable[[str, str], BundleMap],
    usage: str,
) -> None:
    """Drive the bundle-builder CLI."""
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
    output_dir = positional[2] if len(positional) == 3 else bundles_dir()

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, "START", "END")
    except ValueError as exc:
        logger.error("%s", exc)
        sys.exit(1)

    try:
        day_bundles = build_fn(start_day.isoformat(), end_day.isoformat())
    except Exception:
        logger.exception("bundle build failed")
        sys.exit(1)

    if flags["summary"]:
        print_summary(day_bundles)

    if flags["dry_run"]:
        print_dry_run(day_bundles, output_dir)
        return

    write_bundles(day_bundles, output_dir, force=flags["force"])
