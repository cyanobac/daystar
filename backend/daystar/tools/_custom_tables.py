"""Shared column config for the custom-table backup/restore tools.

The "custom" tables are the user-entered Daystar sources (no assembler/importer):
food catalog + meal log, work types + work sessions, and notes. The dict order is
the safe **insert** order — parents before children so foreign keys are satisfied
(reverse it to clear/delete). Columns are listed explicitly so the JSON is stable
and the restore can rely on the ordering.
"""

# Parent tables first (food_types, work_types, note_content), then their children
# (foods -> food_types, work_sessions -> work_types, notes -> note_content).
TABLES: dict[str, list[str]] = {
    "food_types": [
        "id",
        "food_name",
        "food_type",
        "qualifiers",
        "score",
        "created_at",
        "updated_at",
    ],
    "work_types": ["id", "item", "details", "created_at", "updated_at"],
    "note_content": ["id", "content", "created_at", "updated_at"],
    "foods": ["id", "start_ts", "end_ts", "food_id", "qty", "details", "created_at", "updated_at"],
    "work_sessions": ["id", "start_ts", "end_ts", "type_id", "details", "created_at", "updated_at"],
    "notes": ["id", "ts", "note_id", "note_type", "created_at", "updated_at"],
}

# Columns that hold datetimes; the restore parses ISO strings back to datetime
# before insert (the connector binds datetime objects cleanly).
DATETIME_COLUMNS = frozenset({"start_ts", "end_ts", "ts", "created_at", "updated_at"})
