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

    Strips ``--`` line comments and ``/* */`` block comments, then splits on
    top-level ``;``. A single scan tracks string/identifier literals (``'``,
    ``"``, `````), so a ``;`` or ``--`` *inside* a literal does not split or
    truncate a statement, and a ``;`` inside a comment is simply gone. Blank
    chunks are dropped.
    """
    statements: list[str] = []
    buf: list[str] = []
    quote: str | None = None  # the open quote char while inside a literal
    i, n = 0, len(sql_text)

    while i < n:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < n else ""

        if quote is not None:
            buf.append(ch)
            if ch == quote:
                if nxt == quote:  # doubled-quote escape ('' or "")
                    buf.append(nxt)
                    i += 2
                    continue
                quote = None
            i += 1
            continue

        if ch in ("'", '"', "`"):
            quote = ch
            buf.append(ch)
        elif ch == "-" and nxt == "-":  # line comment -> skip to newline
            while i < n and sql_text[i] != "\n":
                i += 1
            continue
        elif ch == "/" and nxt == "*":  # block comment -> skip to */
            i += 2
            while i < n and not (sql_text[i] == "*" and sql_text[i + 1 : i + 2] == "/"):
                i += 1
            i += 2
            continue
        elif ch == ";":  # statement boundary
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        else:
            buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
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

    with open(sql_path, encoding="utf-8") as f:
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
