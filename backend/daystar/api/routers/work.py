"""Work-session quick-entry routes: catalog listing + work-session CRUD.

Mirrors ``routers/foods.py`` (the second user data-entry path). Reads/writes the
``work_sessions`` table against the existing ``work_types`` catalog; creating new
catalog entries is out of scope. Responses reuse the bundle's work shape via
``bundler/normalize.py:normalize_work_session``.
"""

from __future__ import annotations

from typing import Annotated

import mariadb
from fastapi import APIRouter, Depends, HTTPException, Query

from daystar.api import work_queries
from daystar.api.schemas import WorkCreateRequest, WorkSessionDTO, WorkTypeDTO
from daystar.bundler import normalize
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["work"])


def _work_type_dto(row: dict) -> WorkTypeDTO:
    return WorkTypeDTO(id=row["id"], name=row["item"], description=row.get("details"))


@router.get("/work-types", response_model=list[WorkTypeDTO])
def list_work_types(db: Annotated[DbSession, Depends(get_db)]) -> list[WorkTypeDTO]:
    """The work-type catalog, ordered by ``item`` for the picker."""
    return [_work_type_dto(row) for row in work_queries.fetch_work_types(db)]


@router.get("/work-sessions", response_model=list[WorkSessionDTO])
def list_recent_work_sessions(
    db: Annotated[DbSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[WorkSessionDTO]:
    """Most recent work sessions first; the client pages by ``limit``/``offset``."""
    return [
        normalize.normalize_work_session(row)
        for row in work_queries.fetch_recent_work_sessions(db, limit, offset)
    ]


# Static path, declared before the dynamic /{work_session_id} routes.
@router.get("/work-sessions/open", response_model=WorkSessionDTO | None)
def get_open_work_session(db: Annotated[DbSession, Depends(get_db)]) -> WorkSessionDTO | None:
    """The currently-open work session (``end_ts`` NULL), or ``null`` if none.

    The entry screen prefills this on open so a single Update completes it.
    """
    row = work_queries.fetch_open_work_session(db)
    return normalize.normalize_work_session(row) if row is not None else None


@router.post("/work-sessions", response_model=WorkSessionDTO, status_code=201)
def create_work_session(
    body: WorkCreateRequest, db: Annotated[DbSession, Depends(get_db)]
) -> WorkSessionDTO:
    """Log one work session; a bad ``type_id`` (FK violation) maps to 400."""
    try:
        new_id = work_queries.insert_work_session(
            db, body.start_ts, body.end_ts, body.type_id, body.details
        )
    except mariadb.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"invalid type_id {body.type_id}") from exc
    row = work_queries.fetch_work_session_by_id(db, new_id)
    return normalize.normalize_work_session(row)


@router.put("/work-sessions/{work_session_id}", response_model=WorkSessionDTO)
def update_work_session(
    work_session_id: int, body: WorkCreateRequest, db: Annotated[DbSession, Depends(get_db)]
) -> WorkSessionDTO:
    """Replace one work session's fields; 404 if absent, 400 on a bad ``type_id``."""
    try:
        row = work_queries.update_work_session(
            db, work_session_id, body.start_ts, body.end_ts, body.type_id, body.details
        )
    except mariadb.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"invalid type_id {body.type_id}") from exc
    if row is None:
        raise HTTPException(status_code=404, detail=f"work session {work_session_id} not found")
    return normalize.normalize_work_session(row)


@router.delete("/work-sessions/{work_session_id}", status_code=204)
def delete_work_session(work_session_id: int, db: Annotated[DbSession, Depends(get_db)]) -> None:
    """Delete one work session; 404 if the id doesn't exist."""
    if work_queries.delete_work_session(db, work_session_id) == 0:
        raise HTTPException(status_code=404, detail=f"work session {work_session_id} not found")
