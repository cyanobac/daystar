"""Health and readiness routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from daystar.api.schemas import HealthResponse
from daystar.api.version import app_version
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"description": "Database unavailable"}},
)
def health(db: Annotated[DbSession, Depends(get_db)]) -> HealthResponse:
    """Return API liveness plus database readiness."""
    db.query("SELECT 1", fetch="one")
    return HealthResponse(status="ok", database="up", version=app_version())
