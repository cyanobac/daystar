"""Offline guards for the custom-table backup/restore config.

Keeps the shared TABLES config from drifting away from database/schema.sql and
from violating the parent-before-child insert ordering its foreign keys require.
"""

import re
from pathlib import Path

from daystar.tools._custom_tables import DATETIME_COLUMNS, TABLES
from daystar.tools.apply_schema import DEFAULT_SCHEMA_PATH, split_statements

# Lines inside a CREATE TABLE that begin a constraint/index, not a column.
_NON_COLUMN = re.compile(r"^(PRIMARY|FOREIGN|UNIQUE|INDEX|KEY|CONSTRAINT)\b", re.IGNORECASE)


def _schema_columns(table: str) -> set[str]:
    """Column names declared for ``table`` in schema.sql."""
    for stmt in split_statements(Path(DEFAULT_SCHEMA_PATH).read_text()):
        m = re.match(
            rf"CREATE TABLE IF NOT EXISTS {table}\s*\((.*)\)\s*$", stmt, re.DOTALL | re.IGNORECASE
        )
        if not m:
            continue
        cols = set()
        for line in m.group(1).splitlines():
            line = line.strip().rstrip(",")
            if not line or _NON_COLUMN.match(line):
                continue
            cols.add(line.split()[0])
        return cols
    raise AssertionError(f"table {table} not found in schema.sql")


def test_tables_columns_exist_in_schema():
    for table, columns in TABLES.items():
        schema_cols = _schema_columns(table)
        missing = set(columns) - schema_cols
        assert not missing, f"{table}: columns not in schema: {missing}"


def test_parents_precede_children():
    order = list(TABLES)
    # (child, parent) pairs from the foreign keys.
    for child, parent in [
        ("foods", "food_types"),
        ("work_sessions", "work_types"),
        ("notes", "note_content"),
    ]:
        assert order.index(parent) < order.index(child), f"{parent} must precede {child}"


def test_datetime_columns_are_real_columns():
    all_columns = {c for cols in TABLES.values() for c in cols}
    assert DATETIME_COLUMNS <= all_columns
