"""In-process registry tracking on-demand ``ensure_day_data`` jobs by day.

The web UI fires a background fetch and then polls for its status, so the result
must outlive the request that started it. This is a thread-safe module-level dict
keyed by day ISO string — sufficient for the single-process dev uvicorn the app
runs under. It is **not** shared across worker processes; a multi-worker
deployment would need an external store (Redis, the DB, etc.).
"""

from __future__ import annotations

import threading
from datetime import date, datetime
from typing import Any

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}


def _key(day: date) -> str:
    return day.isoformat()


def get(day: date) -> dict[str, Any]:
    """Current job entry for a day, or an ``idle`` placeholder if none exists."""
    with _lock:
        entry = _jobs.get(_key(day))
        return dict(entry) if entry else {"day": _key(day), "status": "idle"}


def is_running(day: date) -> bool:
    with _lock:
        entry = _jobs.get(_key(day))
        return bool(entry and entry["status"] == "running")


def start(day: date) -> dict[str, Any]:
    """Mark a day's job as running and return the entry."""
    entry = {
        "day": _key(day),
        "status": "running",
        "started_at": datetime.now().isoformat(),
    }
    with _lock:
        _jobs[_key(day)] = entry
        return dict(entry)


def finish(day: date, result: dict[str, Any]) -> None:
    """Record a successful run (``result`` is the ``ensure_day_data`` return)."""
    with _lock:
        _jobs[_key(day)] = {
            "day": _key(day),
            "status": "done",
            "fetched": result.get("fetched", []),
            "sources": result.get("sources"),
            "errors": result.get("errors", {}),
            "finished_at": datetime.now().isoformat(),
        }


def fail(day: date, exc: Exception) -> None:
    with _lock:
        _jobs[_key(day)] = {
            "day": _key(day),
            "status": "error",
            "error": str(exc),
            "finished_at": datetime.now().isoformat(),
        }
