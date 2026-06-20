"""Database queries for the work-session quick-entry endpoints.

Session-first helpers (like ``foods_queries.py`` / ``bundler/queries.py``): each
takes the injected ``DbSession`` first. Writes go through ``session.execute`` /
the cursor (for ``lastrowid``); the surrounding ``get_db()`` transaction owns the
commit/rollback boundary.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from daystar.core.database import DbSession

# Shared SELECT for a single work session joined to its catalog row, reusing the
# shape from ``bundler/queries.py:fetch_work_sessions_for_window``. No signed
# cast is needed (work has no negative TINYINT columns like food.score).
_WORK_SESSION_SELECT = """
    SELECT
        ws.id,
        ws.start_ts,
        ws.end_ts,
        ws.details,
        ws.type_id,
        wt.item AS work_type,
        wt.details AS work_type_description
    FROM work_sessions ws
    JOIN work_types wt ON wt.id = ws.type_id
"""


def fetch_work_types(session: DbSession) -> list[dict[str, Any]]:
    """All catalog entries, ordered for the picker (by ``item``)."""
    return session.query(
        """
        SELECT id, item, details
        FROM work_types
        ORDER BY item
        """
    )


def fetch_recent_work_sessions(session: DbSession, limit: int, offset: int) -> list[dict[str, Any]]:
    """The recent work-sessions page, newest first (``start_ts DESC``)."""
    return session.query(
        f"{_WORK_SESSION_SELECT} ORDER BY ws.start_ts DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )


def fetch_work_session_by_id(session: DbSession, work_session_id: int) -> dict[str, Any] | None:
    """One work session by id (or ``None``)."""
    return session.query(
        f"{_WORK_SESSION_SELECT} WHERE ws.id = ?",
        (work_session_id,),
        fetch="one",
    )


def fetch_open_work_session(session: DbSession) -> dict[str, Any] | None:
    """The currently-open work session (``end_ts IS NULL``), or ``None``.

    There should be at most one open session (the user never logs two in
    parallel); the most-recently-started wins if that ever isn't true.
    """
    return session.query(
        f"{_WORK_SESSION_SELECT} WHERE ws.end_ts IS NULL ORDER BY ws.start_ts DESC LIMIT 1",
        fetch="one",
    )


def insert_work_session(
    session: DbSession,
    start_ts: datetime,
    end_ts: datetime | None,
    type_id: int,
    details: str | None,
) -> int:
    """Insert one work session; return its new id (``cursor.lastrowid``)."""
    with session.connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO work_sessions (start_ts, end_ts, type_id, details)
            VALUES (?, ?, ?, ?)
            """,
            (start_ts, end_ts, type_id, details),
        )
        return cur.lastrowid


def update_work_session(
    session: DbSession,
    work_session_id: int,
    start_ts: datetime,
    end_ts: datetime | None,
    type_id: int,
    details: str | None,
) -> dict[str, Any] | None:
    """Update one work session in place and return the updated row.

    Returns ``None`` when no such id exists (the UPDATE matches nothing) — which
    the route maps to 404. MariaDB has no ``UPDATE ... RETURNING``, so this reads
    the row back in the same session (UPDATE + SELECT, no separate pre-check).
    """
    session.execute(
        """
        UPDATE work_sessions
        SET start_ts = ?, end_ts = ?, type_id = ?, details = ?
        WHERE id = ?
        """,
        (start_ts, end_ts, type_id, details, work_session_id),
    )
    return fetch_work_session_by_id(session, work_session_id)


def delete_work_session(session: DbSession, work_session_id: int) -> int:
    """Delete one work session by id; return the affected row count."""
    return session.execute("DELETE FROM work_sessions WHERE id = ?", (work_session_id,))
