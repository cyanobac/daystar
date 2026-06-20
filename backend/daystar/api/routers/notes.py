"""Notes quick-entry routes: note CRUD (the third user data-entry path).

Mirrors ``routers/work.py``. A note is a point-in-time event whose body lives in
``note_content`` and whose timestamp/period lives in ``notes``; the router maps
the period label (``day`` / ``week`` / ``month`` / ``year``) to the stored TINYINT
and back. Unlike foods/work there is no catalog to pick from (the body is created
inline) and no FK/400 path. Responses reuse the bundle's note shape via
``bundler/normalize.py:normalize_note``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from daystar.api import notes_queries
from daystar.api.schemas import NoteCreateRequest, NoteDTO
from daystar.bundler import normalize
from daystar.bundler.normalize import NOTE_TYPE_BY_LABEL
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["notes"])


@router.get("/notes", response_model=list[NoteDTO])
def list_recent_notes(
    db: Annotated[DbSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NoteDTO]:
    """Most recent notes first; the client pages by ``limit`` / ``offset``."""
    return [
        normalize.normalize_note(row) for row in notes_queries.fetch_recent_notes(db, limit, offset)
    ]


@router.post("/notes", response_model=NoteDTO, status_code=201)
def create_note(body: NoteCreateRequest, db: Annotated[DbSession, Depends(get_db)]) -> NoteDTO:
    """Log one note (creates its body row + event row)."""
    new_id = notes_queries.insert_note(
        db, body.ts, body.content, NOTE_TYPE_BY_LABEL[body.note_type]
    )
    return normalize.normalize_note(notes_queries.fetch_note_by_id(db, new_id))


@router.put("/notes/{note_id}", response_model=NoteDTO)
def update_note(
    note_id: int, body: NoteCreateRequest, db: Annotated[DbSession, Depends(get_db)]
) -> NoteDTO:
    """Replace one note's body + fields; 404 if absent."""
    row = notes_queries.update_note(
        db, note_id, body.ts, body.content, NOTE_TYPE_BY_LABEL[body.note_type]
    )
    if row is None:
        raise HTTPException(status_code=404, detail=f"note {note_id} not found")
    return normalize.normalize_note(row)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, db: Annotated[DbSession, Depends(get_db)]) -> None:
    """Delete one note and its owned body row; 404 if the id doesn't exist."""
    if notes_queries.delete_note(db, note_id) == 0:
        raise HTTPException(status_code=404, detail=f"note {note_id} not found")
