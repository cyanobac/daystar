#!/usr/bin/env python3
"""
Apple importer — upserts assembled Apple day files (backend/assemblies/apple/)
into the database: workouts, apple_metrics, and daily_hr_samples.

Usage:
    python -m daystar.importer.apple [--force] [--summary] [--dry-run] [--verbose] [START [END [ASSEMBLIES_DIR]]]

--force deletes existing rows for the day before re-inserting. With no dates it
defaults to today; END is inclusive.
"""

import sys

from daystar.importer.import_metrics import import_apple_metrics
from daystar.importer.import_workouts import import_workouts
from daystar.importer.runner import run_importer


def main():
    run_importer(
        sys.argv[1:],
        source="apple",
        import_fns=[import_workouts, import_apple_metrics],
        summary_keys=["workouts", "context", "daily_hr"],
        usage=__doc__,
    )


if __name__ == "__main__":
    main()
