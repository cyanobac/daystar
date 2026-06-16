#!/usr/bin/env python3
"""
Bundle builder — reads the imported DB state and writes one semantic JSON bundle
per circadian day to backend/bundles/bundle_YYYY-MM-DD.json.

Usage:
    python -m daystar.bundler.build [--force] [--summary] [--dry-run] [--verbose] [START [END [OUTDIR]]]

With no dates it defaults to today; one date means a single day; END is inclusive.
OUTDIR defaults to backend/bundles/.
"""

from __future__ import annotations

import sys
from datetime import timedelta

from daystar.bundler.builder import build_bundle
from daystar.bundler.runner import run_bundler
from daystar.bundler.types import BundleMap
from daystar.core.cli_helpers import parse_day_pair


def build_bundles(start_str: str, end_str: str) -> BundleMap:
    """Build bundles for an inclusive day range."""
    start_day, end_day = parse_day_pair(start_str, end_str, start_name="START", end_name="END")

    bundles: BundleMap = {}
    day = start_day
    while day <= end_day:
        bundles[day.isoformat()] = build_bundle(day)
        day += timedelta(days=1)
    return bundles


def main() -> None:
    run_bundler(sys.argv[1:], build_fn=build_bundles, usage=__doc__)


if __name__ == "__main__":
    main()
