#!/usr/bin/env python3
"""Apply a SQL file (default: database/schema.sql) to the configured database.

A small, dependency-free alternative to running schema.sql by hand in a DB GUI.
``database/schema.sql`` is the single source of truth and its statements are
idempotent (CREATE TABLE IF NOT EXISTS, DROP TABLE IF EXISTS), so this is safe
to re-run: edit schema.sql, then run it.

Usage:
    python -m daystar.tools.apply_schema [--verbose] [SQL_FILE]

With no SQL_FILE it applies database/schema.sql. Connection settings come from
the same .env the rest of daystar uses.
"""

import logging
import os
import sys

from daystar.core.database import get_connection
from daystar.core.logging_setup import configure_logging

logger = logging.getLogger(__name__)

# database/schema.sql lives at the repo root, three levels up from this file
# (backend/daystar/tools/ -> backend/daystar -> backend -> repo root).
DEFAULT_SCHEMA_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "database", "schema.sql")
)


def split_statements(sql_text: str) -> list[str]:
    """Split a SQL script into individual statements.

    Splits on ``;`` and drops chunks that are blank or only full-line ``--``
    comments. Inline comments (code followed by ``--``) are preserved and are
    harmless to the server.
    """
    statements = []
    for chunk in sql_text.split(";"):
        lines = [
            ln for ln in chunk.splitlines()
            if ln.strip() and not ln.strip().startswith("--")
        ]
        if lines:
            statements.append("\n".join(lines).strip())
    return statements


def _table_names(cursor) -> set:
    cursor.execute("SHOW TABLES")
    return {row[0] for row in cursor.fetchall()}


def main():
    args = sys.argv[1:]
    configure_logging("--verbose" in args)

    positional = [a for a in args if not a.startswith("-")]
    sql_path = positional[0] if positional else DEFAULT_SCHEMA_PATH

    if not os.path.exists(sql_path):
        logger.error("SQL file not found: %s", sql_path)
        sys.exit(1)

    with open(sql_path, "r", encoding="utf-8") as f:
        statements = split_statements(f.read())

    logger.info("applying %s (%d statements)", sql_path, len(statements))

    with get_connection() as conn:
        cursor = conn.cursor()
        before = _table_names(cursor)

        for stmt in statements:
            cursor.execute(stmt)

        conn.commit()
        after = _table_names(cursor)

    for table in sorted(after - before):
        logger.info("+ created %s", table)
    for table in sorted(before - after):
        logger.info("- dropped %s", table)
    if before == after:
        logger.info("no table changes (already up to date)")

    logger.info("done.")


if __name__ == "__main__":
    main()
