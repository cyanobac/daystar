"""Shared CLI scaffolding for the per-source assemblers.

A source-specific assembler (oura.py, apple.py) provides an ``assemble_fn`` that
returns ``{day_str: payload}`` and calls :func:`run_assembler`, which handles
flag parsing, summary/dry-run reporting, and writing one JSON file per day to
``backend/assemblies/<source>/``.
"""

import json
import logging
import os
import sys
from collections.abc import Callable

from daystar.assembler.common import serialize_for_json
from daystar.core.cli_helpers import parse_pipeline_flags, parse_zero_one_two_day_args
from daystar.core.logging_setup import configure_logging
from daystar.core.paths import assemblies_dir

logger = logging.getLogger(__name__)


def _field_parts(payload: dict) -> str:
    """Render per-field counts for a payload (lists -> count, else has/no)."""
    parts = []
    for key, value in payload.items():
        if key == "day":
            continue
        if isinstance(value, list):
            parts.append(f"{len(value)} {key}")
        else:
            parts.append(f"{'has' if value else 'no'} {key}")
    return ", ".join(parts)


def print_summary(day_payloads: dict[str, dict]) -> None:
    print("\n=== Summary ===")
    for day_str, payload in sorted(day_payloads.items()):
        print(f"  {day_str}: {_field_parts(payload)}")


def print_dry_run(day_payloads: dict[str, dict], output_dir: str) -> None:
    print("\n=== Dry Run - No Files Written ===")
    print(f"Output directory: {output_dir}\n")
    for day_str, payload in sorted(day_payloads.items()):
        out_path = os.path.join(output_dir, f"day_{day_str}.json")
        size = len(json.dumps(serialize_for_json(payload)))
        print(f"  {day_str}: {_field_parts(payload)}")
        print(f"    would write {out_path} ({size:,} bytes)\n")


def write_payloads(day_payloads: dict[str, dict], output_dir: str, force: bool = False) -> None:
    os.makedirs(output_dir, exist_ok=True)
    for day_str, payload in sorted(day_payloads.items()):
        out_path = os.path.join(output_dir, f"day_{day_str}.json")
        if os.path.exists(out_path) and not force:
            logger.info("skipping existing file: %s (use --force to overwrite)", out_path)
            continue
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(serialize_for_json(payload), f, indent=2, ensure_ascii=False)
        logger.info("wrote %s", out_path)


def run_assembler(
    argv,
    *,
    source: str,
    assemble_fn: Callable[..., dict[str, dict]],
    usage: str,
    accepts_path: bool = False,
    default_path: str = None,
) -> None:
    """Drive a per-source assembler CLI.

    ``assemble_fn`` is called as ``assemble_fn(start_str, end_str)`` or, when
    ``accepts_path`` is set, ``assemble_fn(start_str, end_str, path)``.
    """
    if "--help" in argv or "-h" in argv:
        print(usage)
        return

    flags, positional = parse_pipeline_flags(argv)
    configure_logging(flags["verbose"])

    max_positional = 3 if accepts_path else 2
    if len(positional) > max_positional:
        print(usage, file=sys.stderr)
        sys.exit(1)

    start_arg = positional[0] if len(positional) >= 1 else None
    end_arg = positional[1] if len(positional) >= 2 else None

    try:
        start_day, end_day = parse_zero_one_two_day_args(start_arg, end_arg, "START", "END")
    except ValueError as e:
        logger.error("%s", e)
        sys.exit(1)

    start_str, end_str = start_day.isoformat(), end_day.isoformat()

    try:
        if accepts_path:
            path = positional[2] if len(positional) == 3 else default_path
            day_payloads = assemble_fn(start_str, end_str, path)
        else:
            day_payloads = assemble_fn(start_str, end_str)
    except Exception:
        logger.exception("assembly failed")
        sys.exit(1)

    output_dir = assemblies_dir(source)

    if flags["summary"]:
        print_summary(day_payloads)

    if flags["dry_run"]:
        print_dry_run(day_payloads, output_dir)
        return

    write_payloads(day_payloads, output_dir, force=flags["force"])
