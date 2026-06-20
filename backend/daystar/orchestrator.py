"""On-demand pipeline orchestration for a single circadian day.

Composes the existing per-source assemble + import functions so the API (and, in
principle, a future CLI) can fetch/assemble/import a day's data on demand instead
of requiring the user to run each stage by hand.

Only **Oura** is a true cloud fetch. **Apple** reads local export JSON in
``backend/workouts/`` and **Stress** reads local CSVs in ``backend/stresscharts/``
— "fetching" those just re-imports whatever local files happen to exist. A source
that produced no data (no local file, empty API response) is a successful empty
attempt, not an error; genuine per-source failures are caught and reported in the
returned ``errors`` map so one bad source never sinks the others.
"""

from __future__ import annotations

import logging
import os
from datetime import date

from daystar.assembler.apple import assemble_apple
from daystar.assembler.common import serialize_for_json
from daystar.assembler.oura import assemble_oura
from daystar.bundler import queries
from daystar.core.database import DbSession, transaction
from daystar.core.paths import stresscharts_dir, workouts_dir
from daystar.importer.apple import import_apple_metrics, import_workouts
from daystar.importer.oura import import_oura_metrics, import_sessions, import_sleeps
from daystar.importer.stress import csv_path_for_day, parse_stress_csv, upsert_stress_samples

logger = logging.getLogger(__name__)

ALL_SOURCES = ("oura", "apple", "stress")


def _import_oura(session: DbSession, day_str: str, *, force: bool) -> None:
    # The importers consume the JSON-on-disk shape (datetimes as ISO strings, see
    # assembler/runner.write_payloads), so serialize the in-memory payload the
    # same way before handing it over — we just skip the file round-trip.
    payloads = serialize_for_json(assemble_oura(day_str, day_str))
    for key, payload in payloads.items():
        day = date.fromisoformat(key)
        import_sleeps(session, day, payload, do_delete=force)
        import_sessions(session, day, payload, do_delete=force)
        import_oura_metrics(session, day, payload, do_delete=force)


def _import_apple(session: DbSession, day_str: str, *, force: bool) -> None:
    try:
        payloads = serialize_for_json(assemble_apple(day_str, day_str, workouts_dir()))
    except FileNotFoundError:
        # No local Apple export at all — a successful empty attempt.
        logger.debug("no Apple export found under %s", workouts_dir())
        return
    for key, payload in payloads.items():
        day = date.fromisoformat(key)
        import_workouts(session, day, payload, do_delete=force)
        import_apple_metrics(session, day, payload, do_delete=force)


def _import_stress(session: DbSession, day: date) -> None:
    path = csv_path_for_day(day, stresscharts_dir())
    if not os.path.exists(path):
        logger.debug("no stress CSV for %s", day.isoformat())
        return
    upsert_stress_samples(session, parse_stress_csv(path))


def ensure_day_data(
    day: date,
    *,
    sources: list[str] | None = None,
    force: bool = False,
    session: DbSession | None = None,
) -> dict:
    """Assemble + import the requested sources for one circadian day.

    ``sources`` selects which of oura/apple/stress to (re)fetch; when ``None`` and
    not ``force``, only the sources currently missing for ``day`` are fetched.
    ``force`` re-fetches all three (deleting existing Oura/Apple rows first).
    A ``session`` may be injected (the caller owns the transaction); otherwise a
    short-lived ``transaction()`` is opened and committed here.

    Returns ``{"day", "fetched": [...], "sources": {...}, "errors": {...}}``.
    """
    day_str = day.isoformat()

    if session is None:
        with transaction() as own_session:
            result = ensure_day_data(day, sources=sources, force=force, session=own_session)
            own_session.commit()
            return result

    if force:
        targets = list(ALL_SOURCES)
    elif sources is not None:
        targets = [s for s in sources if s in ALL_SOURCES]
    else:
        present = queries.fetch_day_sources(session, day)
        targets = [s for s in ALL_SOURCES if not present[s]]

    fetched: list[str] = []
    errors: dict[str, str] = {}
    for source in targets:
        try:
            if source == "oura":
                _import_oura(session, day_str, force=force)
            elif source == "apple":
                _import_apple(session, day_str, force=force)
            elif source == "stress":
                _import_stress(session, day)
            fetched.append(source)
        except Exception as exc:  # noqa: BLE001 — report per source, never abort the run
            logger.exception("ensure_day_data: %s failed for %s", source, day_str)
            errors[source] = str(exc)

    return {
        "day": day_str,
        "fetched": fetched,
        "sources": queries.fetch_day_sources(session, day),
        "errors": errors,
    }
