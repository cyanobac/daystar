"""Per-day bundle and index routes."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from daystar.api import jobs
from daystar.api.schemas import (
    BundleResponse,
    DayIndexEntry,
    EnsureRequest,
    EnsureStatusResponse,
    Summary,
)
from daystar.bundler import queries
from daystar.bundler.builder import build_bundle
from daystar.core.circadian import find_circadian_day
from daystar.core.database import DbSession, get_db
from daystar.orchestrator import ensure_day_data

logger = logging.getLogger(__name__)

router = APIRouter(tags=["days"])


def _current_circadian_day() -> date:
    """The circadian day 'now' falls in (before 04:00 still belongs to yesterday)."""
    return find_circadian_day(datetime.now(), None)


def _run_ensure(day: date, force: bool) -> None:
    """Background worker: assemble+import a day and record the outcome."""
    try:
        result = ensure_day_data(day, force=force)
        jobs.finish(day, result)
    except Exception as exc:  # noqa: BLE001 — surfaced via the status endpoint
        logger.exception("ensure job failed for %s", day.isoformat())
        jobs.fail(day, exc)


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


@router.post("/days/{day}/ensure", response_model=EnsureStatusResponse, status_code=202)
def ensure_day(
    day: date,
    body: EnsureRequest,
    background: BackgroundTasks,
) -> EnsureStatusResponse:
    """Start a background assemble+import for a day; poll GET for completion.

    Re-fetches sources that are missing for the day (or all three when
    ``force``). If a job is already running for the day, its current status is
    returned untouched. Future circadian days are rejected.
    """
    if day > _current_circadian_day():
        raise HTTPException(status_code=400, detail=f"cannot fetch a future day {day.isoformat()}")

    if not jobs.is_running(day):
        jobs.start(day)
        background.add_task(_run_ensure, day, body.force)

    return EnsureStatusResponse(**jobs.get(day))


@router.get("/days/{day}/ensure", response_model=EnsureStatusResponse)
def ensure_status(day: date) -> EnsureStatusResponse:
    """Return the status of the on-demand fetch job for a day (``idle`` if none)."""
    return EnsureStatusResponse(**jobs.get(day))
