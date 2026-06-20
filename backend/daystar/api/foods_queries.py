"""Database queries for the foods quick-entry endpoints.

Session-first helpers (like ``bundler/queries.py``): each takes the injected
``DbSession`` as its first argument. Writes go through ``session.execute`` /
the underlying cursor (for ``lastrowid``); the surrounding ``get_db()``
transaction owns the commit/rollback boundary.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from daystar.core.database import DbSession

# Shared SELECT for a single food event joined to its catalog row, reusing the
# shape from ``bundler/queries.py:fetch_food_events_for_window`` (incl. the
# signed-TINYINT cast for score under the parameterized/binary protocol).
_FOOD_EVENT_SELECT = """
    SELECT
        m.id,
        m.start_ts,
        m.end_ts,
        m.food_id,
        m.qty,
        m.details,
        f.food_name AS food_name,
        f.food_type AS food_type,
        f.qualifiers,
        -- CAST: the connector returns signed TINYINT as unsigned under the
        -- prepared/binary protocol, so a negative score (-1) would otherwise
        -- come back as 255.
        CAST(f.score AS SIGNED) AS score
    FROM foods m
    JOIN food_types f ON f.id = m.food_id
"""


def fetch_food_types(session: DbSession) -> list[dict[str, Any]]:
    """All catalog entries, ordered for the picker (food_type, food_name)."""
    return session.query(
        """
        SELECT
            id,
            food_name,
            food_type,
            qualifiers,
            CAST(score AS SIGNED) AS score
        FROM food_types
        ORDER BY food_type, food_name
        """
    )


def fetch_recent_foods(session: DbSession, limit: int, offset: int) -> list[dict[str, Any]]:
    """The recent-foods page, newest first (``start_ts DESC``)."""
    return session.query(
        f"{_FOOD_EVENT_SELECT} ORDER BY m.start_ts DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )


def fetch_food_by_id(session: DbSession, food_event_id: int) -> dict[str, Any] | None:
    """One food event by id (or ``None``)."""
    return session.query(
        f"{_FOOD_EVENT_SELECT} WHERE m.id = ?",
        (food_event_id,),
        fetch="one",
    )


def insert_food(
    session: DbSession,
    start_ts: datetime,
    food_id: int,
    qty: int,
    details: str | None,
) -> int:
    """Insert one food event; return its new id (``cursor.lastrowid``)."""
    with session.connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO foods (start_ts, food_id, qty, details)
            VALUES (?, ?, ?, ?)
            """,
            (start_ts, food_id, qty, details),
        )
        return cur.lastrowid


def update_food(
    session: DbSession,
    food_event_id: int,
    start_ts: datetime,
    food_id: int,
    qty: int,
    details: str | None,
) -> dict[str, Any] | None:
    """Update one food event in place and return the updated row.

    Returns ``None`` when no such id exists (the UPDATE matches nothing) — which
    the route maps to 404. MariaDB has no ``UPDATE ... RETURNING``, so this reads
    the row back in the same session; it folds the existence check and the
    response read into a single helper (UPDATE + SELECT, no separate pre-check).
    """
    session.execute(
        """
        UPDATE foods
        SET start_ts = ?, food_id = ?, qty = ?, details = ?
        WHERE id = ?
        """,
        (start_ts, food_id, qty, details, food_event_id),
    )
    return fetch_food_by_id(session, food_event_id)


def delete_food(session: DbSession, food_event_id: int) -> int:
    """Delete one food event by id; return the affected row count."""
    return session.execute("DELETE FROM foods WHERE id = ?", (food_event_id,))
