"""Unit tests for the on-demand single-day pipeline orchestrator.

The assemble/import functions are stubbed so these run offline (no network, no
DB): we only assert which sources get fetched and that failures are isolated.
"""

from datetime import date

import pytest

from daystar import orchestrator

DAY = date(2026, 2, 27)
ALL_PRESENT = {"oura": True, "apple": True, "stress": True}


@pytest.fixture
def record_imports(monkeypatch):
    """Replace the per-source import helpers with call recorders."""
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_import_oura", lambda s, d, force: calls.append("oura"))
    monkeypatch.setattr(orchestrator, "_import_apple", lambda s, d, force: calls.append("apple"))
    monkeypatch.setattr(orchestrator, "_import_stress", lambda s, d: calls.append("stress"))
    monkeypatch.setattr(orchestrator.queries, "fetch_day_sources", lambda s, d: dict(ALL_PRESENT))
    return calls


def test_fetches_only_explicit_sources(record_imports):
    result = orchestrator.ensure_day_data(DAY, sources=["oura"], session=object())

    assert record_imports == ["oura"]
    assert result["fetched"] == ["oura"]
    assert result["sources"] == ALL_PRESENT
    assert result["errors"] == {}


def test_force_fetches_all_three(record_imports):
    orchestrator.ensure_day_data(DAY, force=True, session=object())

    assert set(record_imports) == {"oura", "apple", "stress"}


def test_auto_detects_only_missing_sources(monkeypatch, record_imports):
    monkeypatch.setattr(
        orchestrator.queries,
        "fetch_day_sources",
        lambda s, d: {"oura": True, "apple": False, "stress": False},
    )

    orchestrator.ensure_day_data(DAY, session=object())

    assert record_imports == ["apple", "stress"]


def test_isolates_per_source_errors(monkeypatch, record_imports):
    def boom(*args, **kwargs):
        raise RuntimeError("oura API down")

    monkeypatch.setattr(orchestrator, "_import_oura", boom)

    result = orchestrator.ensure_day_data(DAY, sources=["oura", "apple"], session=object())

    assert result["fetched"] == ["apple"]
    assert "oura" in result["errors"]


def test_import_oura_serializes_datetimes_before_import(monkeypatch):
    """The importers expect the JSON-on-disk shape (ISO strings), not datetimes.

    Regression: the orchestrator skips the assemble→file→reload round-trip, so it
    must serialize the in-memory payload itself or json.dumps() of nested series
    blows up inside the importer.
    """
    import json
    from datetime import datetime

    captured: dict = {}
    raw = {
        "2026-02-27": {
            "sleep": [{"hr": {"timestamp": datetime(2026, 2, 27, 1, 0), "items": [1, 2]}}],
        }
    }
    monkeypatch.setattr(orchestrator, "assemble_oura", lambda a, b: raw)
    monkeypatch.setattr(
        orchestrator,
        "import_sleeps",
        lambda s, d, p, do_delete=False: captured.update(p) or 0,
    )
    monkeypatch.setattr(orchestrator, "import_sessions", lambda s, d, p, do_delete=False: 0)
    monkeypatch.setattr(orchestrator, "import_oura_metrics", lambda s, d, p, do_delete=False: 0)

    orchestrator._import_oura(object(), "2026-02-27", force=False)

    # The payload the importer received must be JSON-serializable (no datetimes).
    json.dumps(captured)
    assert captured["sleep"][0]["hr"]["timestamp"] == "2026-02-27T01:00:00"


def test_import_apple_swallows_missing_export(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("no workouts dir")

    monkeypatch.setattr(orchestrator, "assemble_apple", missing)

    # Should not raise — a missing local export is a successful empty attempt.
    orchestrator._import_apple(object(), "2026-02-27", force=False)
