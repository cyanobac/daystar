"""Foods quick-entry routes: catalog listing + food-event CRUD.

The first user data-entry path in the API. Reads/writes the ``foods`` table
(meal log) against the existing ``food_types`` catalog; creating new catalog
entries is out of scope. Responses reuse the bundle's food shape via
``bundler/normalize.py:normalize_food_event``.
"""

from __future__ import annotations

from typing import Annotated

import mariadb
from fastapi import APIRouter, Depends, HTTPException, Query

from daystar.api import foods_queries
from daystar.api.schemas import FoodCreateRequest, FoodEventDTO, FoodTypeDTO
from daystar.bundler import normalize
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["foods"])


def _food_type_dto(row: dict) -> FoodTypeDTO:
    return FoodTypeDTO(
        id=row["id"],
        name=row["food_name"],
        type=row["food_type"],
        qualifiers=row.get("qualifiers"),
        score=row["score"],
    )


@router.get("/food-types", response_model=list[FoodTypeDTO])
def list_food_types(db: Annotated[DbSession, Depends(get_db)]) -> list[FoodTypeDTO]:
    """The food catalog, ordered ``food_type, food_name`` for the picker."""
    return [_food_type_dto(row) for row in foods_queries.fetch_food_types(db)]


@router.get("/foods", response_model=list[FoodEventDTO])
def list_recent_foods(
    db: Annotated[DbSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[FoodEventDTO]:
    """Most recent food events first; the client pages by ``limit``/``offset``."""
    return [
        normalize.normalize_food_event(row)
        for row in foods_queries.fetch_recent_foods(db, limit, offset)
    ]


@router.post("/foods", response_model=FoodEventDTO, status_code=201)
def create_food(body: FoodCreateRequest, db: Annotated[DbSession, Depends(get_db)]) -> FoodEventDTO:
    """Log one food event; a bad ``food_id`` (FK violation) maps to 400."""
    try:
        new_id = foods_queries.insert_food(db, body.start_ts, body.food_id, body.qty, body.details)
    except mariadb.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"invalid food_id {body.food_id}") from exc
    row = foods_queries.fetch_food_by_id(db, new_id)
    return normalize.normalize_food_event(row)


@router.put("/foods/{food_event_id}", response_model=FoodEventDTO)
def update_food(
    food_event_id: int, body: FoodCreateRequest, db: Annotated[DbSession, Depends(get_db)]
) -> FoodEventDTO:
    """Replace one food event's fields; 404 if absent, 400 on a bad ``food_id``."""
    if foods_queries.fetch_food_by_id(db, food_event_id) is None:
        raise HTTPException(status_code=404, detail=f"food {food_event_id} not found")
    try:
        foods_queries.update_food(
            db, food_event_id, body.start_ts, body.food_id, body.qty, body.details
        )
    except mariadb.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"invalid food_id {body.food_id}") from exc
    return normalize.normalize_food_event(foods_queries.fetch_food_by_id(db, food_event_id))


@router.delete("/foods/{food_event_id}", status_code=204)
def delete_food(food_event_id: int, db: Annotated[DbSession, Depends(get_db)]) -> None:
    """Delete one food event; 404 if the id doesn't exist."""
    if foods_queries.delete_food(db, food_event_id) == 0:
        raise HTTPException(status_code=404, detail=f"food {food_event_id} not found")
