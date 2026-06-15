#!/usr/bin/env python3

"""Shared CLI helpers for day-based pipeline entry points."""

import sys
from datetime import date, datetime
from typing import Sequence, Tuple


_PIPELINE_FLAGS = {
    "--force": "force",
    "-f": "force",
    "--summary": "summary",
    "--dry-run": "dry_run",
    "--verbose": "verbose",
}


def parse_pipeline_flags(argv: Sequence[str]) -> Tuple[dict, list]:
    """Parse leading pipeline flags, returning (flags, remaining positional args).

    Recognizes --force/-f, --summary, --dry-run, --verbose. Stops at the first
    non-flag argument. Exits with an error on an unknown leading flag. Callers
    should handle --help before calling this.
    """
    flags = {"force": False, "summary": False, "dry_run": False, "verbose": False}
    args = list(argv)
    while args and args[0].startswith("-"):
        name = _PIPELINE_FLAGS.get(args[0])
        if name is None:
            print(f"Unknown flag: {args[0]}", file=sys.stderr)
            raise SystemExit(1)
        flags[name] = True
        args = args[1:]
    return flags, args


def parse_day_arg(value: str, arg_name: str = "date") -> date:
    """Parse a single YYYY-MM-DD date argument."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Invalid {arg_name} format: {value!r}. Expected YYYY-MM-DD.") from exc


def parse_day_pair(
    start_value: str,
    end_value: str = None,
    start_name: str = "start_date",
    end_name: str = "end_date",
) -> Tuple[date, date]:
    """Parse start/end YYYY-MM-DD values, allowing end to be omitted."""
    start_day = parse_day_arg(start_value, start_name)
    end_day = start_day if end_value is None else parse_day_arg(end_value, end_name)

    if end_day < start_day:
        raise ValueError(f"{end_name} must be >= {start_name}")

    return start_day, end_day


def parse_zero_one_two_day_args(
    first_value: str = None,
    second_value: str = None,
    start_name: str = "start_date",
    end_name: str = "end_date",
) -> Tuple[date, date]:
    """Parse optional date arguments where 0/1/2 values are allowed.

    0 values -> (today, today)
    1 value  -> (day, day)
    2 values -> (start_day, end_day)
    """
    if first_value is None and second_value is None:
        today = date.today()
        return today, today

    if first_value is None and second_value is not None:
        raise ValueError(f"{start_name} is required when {end_name} is provided")

    if second_value is None:
        return parse_day_pair(first_value, first_value, start_name=start_name, end_name=start_name)

    return parse_day_pair(first_value, second_value, start_name=start_name, end_name=end_name)
