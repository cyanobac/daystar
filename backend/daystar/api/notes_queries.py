"""Database queries for the notes quick-entry endpoints.

Session-first helpers (like ``work_queries.py`` / ``bundler/queries.py``): each
takes the injected ``DbSession`` first. A note is split across two tables — the
body lives in ``note_content`` and the timestamped event in ``notes`` — so writes
touch both (parent ``note_content`` first on insert, child ``notes`` first on
delete). The surrounding ``get_db()`` transaction owns the commit/rollback
boundary.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from daystar.core.database import DbSession

# Shared SELECT for a single note joined to its body, reusing the shape from
# ``bundler/queries.py:fetch_notes_for_window``.
_NOTE_SELECT = """
    SELECT
        dn.id,
        dn.ts,
        dn.note_id,
        dn.note_type AS note_type,
        n.content AS note
    FROM notes dn
    JOIN note_content n ON n.id = dn.note_id
"""


def fetch_recent_notes(session: DbSession, limit: int, offset: int) -> list[dict[str, Any]]:
    """The recent-notes page, newest first (``ts DESC``)."""
    return session.query(
        f"{_NOTE_SELECT} ORDER BY dn.ts DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )


def fetch_note_by_id(session: DbSession, note_id: int) -> dict[str, Any] | None:
    """One note (joined to its body) by the ``notes`` row id, or ``None``."""
    return session.query(
        f"{_NOTE_SELECT} WHERE dn.id = ?",
        (note_id,),
        fetch="one",
    )


def insert_note(session: DbSession, ts: datetime, content: str, note_type: int) -> int:
    """Insert a note: the ``note_content`` body row first, then the ``notes``
    event row referencing it. Returns the new ``notes`` id."""
    with session.connection.cursor() as cur:
        cur.execute("INSERT INTO note_content (content) VALUES (?)", (content,))
        content_id = cur.lastrowid
        cur.execute(
            "INSERT INTO notes (ts, note_id, note_type) VALUES (?, ?, ?)",
            (ts, content_id, note_type),
        )
        return cur.lastrowid


def update_note(
    session: DbSession, note_id: int, ts: datetime, content: str, note_type: int
) -> dict[str, Any] | None:
    """Update a note in place — its body (``note_content.content``) and its event
    fields (``ts`` / ``note_type``). Returns the updated row, or ``None`` when no
    such id exists (which the route maps to 404)."""
    existing = fetch_note_by_id(session, note_id)
    if existing is None:
        return None
    session.execute(
        "UPDATE note_content SET content = ? WHERE id = ?",
        (content, existing["note_id"]),
    )
    session.execute(
        "UPDATE notes SET ts = ?, note_type = ? WHERE id = ?",
        (ts, note_type, note_id),
    )
    return fetch_note_by_id(session, note_id)


def delete_note(session: DbSession, note_id: int) -> int:
    """Delete a note and its owned body row (child ``notes`` first, then the
    ``note_content`` parent). Returns the number of ``notes`` rows deleted (0 when
    the id doesn't exist)."""
    existing = fetch_note_by_id(session, note_id)
    if existing is None:
        return 0
    deleted = session.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    session.execute("DELETE FROM note_content WHERE id = ?", (existing["note_id"],))
    return deleted
