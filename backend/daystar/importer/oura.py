#!/usr/bin/env python3
"""
Oura importer — upserts assembled Oura day files (backend/assemblies/oura/) into
the database: sleeps, sessions, and oura_metrics.

Usage:
    python -m daystar.importer.oura [--force] [--summary] [--dry-run] [--verbose] [START [END [ASSEMBLIES_DIR]]]

--force deletes existing rows for the day before re-inserting. With no dates it
defaults to today; END is inclusive.
"""

import sys

from daystar.importer.import_sleeps import import_sleeps
from daystar.importer.import_sessions import import_sessions
from daystar.importer.import_metrics import import_oura_metrics
from daystar.importer.runner import run_importer


def main():
    run_importer(
        sys.argv[1:],
        source="oura",
        import_fns=[import_sleeps, import_sessions, import_oura_metrics],
        summary_keys=["sleep", "sessions", "metrics", "readiness"],
        usage=__doc__,
    )


if __name__ == "__main__":
    main()
