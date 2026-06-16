"""Build a semantic per-day bundle from the imported database state."""

from __future__ import annotations

import logging
from contextlib import nullcontext
from datetime import date, datetime, time, timedelta

from daystar.bundler import normalize, queries
from daystar.bundler.summary import build_summary, classify_sleep_periods
from daystar.bundler.types import Bundle
from daystar.core.database import DbSession, transaction

logger = logging.getLogger(__name__)


def _normalize_day(day: date | datetime | str) -> date:
    if isinstance(day, datetime):
        return day.date()
    if isinstance(day, str):
        return datetime.strptime(day, "%Y-%m-%d").date()
    if isinstance(day, date):
        return day
    raise TypeError(f"Unsupported day type: {type(day)}")


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    day_start = datetime.combine(day, time(4, 0))
    return day_start, day_start + timedelta(days=1)


def _is_coffee_event(event: dict) -> bool:
    food_name = (event.get("food", {}).get("name") or "").strip().lower()
    food_type = (event.get("food", {}).get("type") or "").strip().lower()
    return event.get("food", {}).get("id") == 1 or food_name == "coffee" or food_type == "coffee"


def _sources_present(
    *, sleeps, sessions, workouts, oura_metrics, apple_metrics, daily_hr_samples, stress_samples
) -> dict[str, bool]:
    return {
        "oura": bool(sleeps or sessions or oura_metrics),
        "apple": bool(workouts or apple_metrics or daily_hr_samples),
        "stress": bool(stress_samples),
    }


def build_bundle(day: date | datetime | str, *, session: DbSession | None = None) -> Bundle:
    """Build the canonical Phase 1 bundle for one circadian day.

    All reads run on a single connection. By default ``build_bundle`` opens its
    own short-lived session; an HTTP handler can instead pass its request-scoped
    ``session`` so the whole build shares the request's connection.
    """
    day_value = _normalize_day(day)
    day_start, day_end = _day_bounds(day_value)

    logger.debug("building bundle for %s (%s -> %s)", day_value, day_start, day_end)

    # Use the injected session, or open one connection for the whole build.
    with nullcontext(session) if session is not None else transaction() as s:
        sleeps = [
            normalize.normalize_sleep(row)
            for row in queries.fetch_sleeps_for_window(s, day_start, day_end)
        ]
        sessions = [
            normalize.normalize_session(row)
            for row in queries.fetch_sessions_for_window(s, day_start, day_end)
        ]
        workouts = [
            normalize.normalize_workout(row)
            for row in queries.fetch_workouts_for_window(s, day_start, day_end)
        ]
        food_events = [
            normalize.normalize_food_event(row)
            for row in queries.fetch_food_events_for_window(s, day_start, day_end)
        ]
        notes = [
            normalize.normalize_note(row)
            for row in queries.fetch_notes_for_window(s, day_start, day_end)
        ]
        work_sessions = [
            normalize.normalize_work_session(row)
            for row in queries.fetch_work_sessions_for_window(s, day_start, day_end)
        ]

        oura_metrics = normalize.normalize_metrics_row(
            queries.fetch_oura_metrics_for_day(s, day_value)
        )
        apple_metrics = normalize.normalize_metrics_row(
            queries.fetch_apple_metrics_for_day(s, day_value)
        )
        derived_metrics = normalize.normalize_metrics_row(
            queries.fetch_derived_metrics_for_day(s, day_value)
        )
        daily_hr_samples = [
            normalize.normalize_daily_hr_sample(row)
            for row in queries.fetch_daily_hr_samples_for_day(s, day_value)
        ]
        stress_samples = [
            normalize.normalize_stress_sample(row)
            for row in queries.fetch_stress_samples_for_day(s, day_value)
        ]

    meals = [event for event in food_events if not _is_coffee_event(event)]
    coffee = [event for event in food_events if _is_coffee_event(event)]

    bundle: Bundle = {
        "bundle_version": "v1",
        "generated_at": datetime.now(),
        "day": day_value,
        "day_start": day_start,
        "day_end": day_end,
        "sources": _sources_present(
            sleeps=sleeps,
            sessions=sessions,
            workouts=workouts,
            oura_metrics=oura_metrics,
            apple_metrics=apple_metrics,
            daily_hr_samples=daily_hr_samples,
            stress_samples=stress_samples,
        ),
        "sleep": classify_sleep_periods(sleeps, day_start, day_end),
        "sessions": sessions,
        "workouts": workouts,
        "meals": meals,
        "coffee": coffee,
        "notes": notes,
        "work": work_sessions,
        "metrics": {
            "oura": oura_metrics,
            "apple": apple_metrics,
            "derived": derived_metrics,
        },
        "timeseries": {
            "daily_hr_samples": daily_hr_samples,
            "stress_samples": stress_samples,
        },
    }
    bundle["summary"] = build_summary(bundle)

    logger.debug(
        "built bundle for %s: %d sleeps, %d sessions, %d workouts, %d HR samples",
        day_value,
        len(sleeps),
        len(sessions),
        len(workouts),
        len(daily_hr_samples),
    )
    return bundle
