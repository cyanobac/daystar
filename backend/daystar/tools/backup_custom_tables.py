"""Back up the user-entered custom tables to a JSON file.

The custom tables are the Daystar sources with no assembler/importer (the user
enters them directly): food_types, work_types, note_content, foods, work_sessions,
notes. The companion ``restore_custom_tables`` reloads the produced file.

Run from ``backend/`` with the venv active:

    python -m daystar.tools.backup_custom_tables
    python -m daystar.tools.backup_custom_tables --out backups/my_backup.json

With no ``--out`` the file is written to backend/backups/ with a timestamped name.
"""

import argparse
import json
import logging
import os
from datetime import date, datetime

from daystar.core.database import get_connection
from daystar.core.logging_setup import configure_logging
from daystar.core.paths import backups_dir
from daystar.tools._custom_tables import TABLES

logger = logging.getLogger(__name__)


def _json_default(value):
    """Serialize datetime/date values as ISO 8601 strings."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def backup(out_path: str) -> None:
    payload = {
        "_meta": {
            "created_at": datetime.now().isoformat(),
            "tables": list(TABLES.keys()),
        },
        "tables": {},
    }

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        for table, columns in TABLES.items():
            col_sql = ", ".join(columns)
            cursor.execute(f"SELECT {col_sql} FROM {table} ORDER BY id")
            rows = cursor.fetchall()
            payload["tables"][table] = rows
            print(f"  {table}: {len(rows)} rows")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False, default=_json_default)

    print(f"Backup written to {out_path}")


def main() -> None:
    default_out = os.path.join(
        backups_dir(), f"custom_tables_backup_{datetime.now():%Y%m%d_%H%M%S}.json"
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        default=default_out,
        help="Output JSON path (default: backend/backups/custom_tables_backup_<ts>.json)",
    )
    parser.add_argument("--verbose", action="store_true", help="DEBUG logging")
    args = parser.parse_args()

    configure_logging(args.verbose)
    backup(args.out)


if __name__ == "__main__":
    main()
