"""Per-day bundle and index routes."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from daystar.api.schemas import BundleResponse, DayIndexEntry, Summary
from daystar.bundler import queries
from daystar.bundler.builder import build_bundle
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["days"])


@router.get("/days", response_model=list[DayIndexEntry])
def list_days(db: Annotated[DbSession, Depends(get_db)]) -> list[DayIndexEntry]:
    """List every circadian day that has source-backed bundle data."""
    return [
        DayIndexEntry(
            date=row["day"],
            sources={
                "oura": row["oura"],
                "apple": row["apple"],
                "stress": row["stress"],
            },
        )
        for row in queries.fetch_days_with_data(db)
    ]


@router.get("/days/{day}/bundle", response_model=BundleResponse)
def get_day_bundle(day: date, db: Annotated[DbSession, Depends(get_db)]) -> BundleResponse:
    """Build and return the full bundle for one circadian day."""
    return build_bundle(day, session=db)


@router.get("/days/{day}/summary", response_model=Summary)
def get_day_summary(day: date, db: Annotated[DbSession, Depends(get_db)]) -> Summary:
    """Build and return the summary block for one circadian day."""
    return build_bundle(day, session=db)["summary"]
