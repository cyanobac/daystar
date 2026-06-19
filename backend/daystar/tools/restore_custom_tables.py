"""Restore the user-entered custom tables from a JSON backup.

Reloads a file produced by ``backup_custom_tables`` (or the rewritten Nightstar
seed). Rows are inserted parent-before-child (food_types/work_types/note_content,
then foods/work_sessions/notes) so foreign keys are satisfied. With ``--clear``,
existing rows are deleted in the reverse order first. The whole run is one
transaction: it commits on success, rolls back on any error.

Run from ``backend/`` with the venv active:

    python -m daystar.tools.restore_custom_tables backups/custom_tables_seed.json
    python -m daystar.tools.restore_custom_tables <file> --clear   # wipe first
"""

import argparse
import json
import logging
from datetime import datetime

from daystar.core.database import transaction
from daystar.core.logging_setup import configure_logging
from daystar.tools._custom_tables import DATETIME_COLUMNS, TABLES

logger = logging.getLogger(__name__)


def _coerce(column: str, value):
    """Parse ISO datetime strings back to datetime; pass everything else through."""
    if value is not None and column in DATETIME_COLUMNS and isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


def restore(in_path: str, clear: bool) -> None:
    with open(in_path, encoding="utf-8") as f:
        payload = json.load(f)

    tables = payload.get("tables", {})

    with transaction() as session:
        if clear:
            # Delete children before parents to respect foreign keys.
            for table in reversed(list(TABLES.keys())):
                removed = session.execute(f"DELETE FROM {table}")
                print(f"  cleared {table}: {removed} rows removed")

        for table, columns in TABLES.items():
            rows = tables.get(table, [])
            if not rows:
                print(f"  {table}: no rows in backup, skipping")
                continue

            col_sql = ", ".join(columns)
            placeholders = ", ".join(["?"] * len(columns))
            insert_sql = f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})"
            values = [tuple(_coerce(c, row.get(c)) for c in columns) for row in rows]
            session.execute_many(insert_sql, values)
            print(f"  {table}: {len(values)} rows inserted")

    print(f"Restore complete from {in_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the JSON backup file")
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Delete existing rows in the target tables before inserting",
    )
    parser.add_argument("--verbose", action="store_true", help="DEBUG logging")
    args = parser.parse_args()

    configure_logging(args.verbose)
    restore(args.input, args.clear)


if __name__ == "__main__":
    main()
