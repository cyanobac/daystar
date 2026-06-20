import json
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path

import mariadb
import pytest
from fastapi.testclient import TestClient

from daystar.api import jobs as jobs_registry
from daystar.api.main import create_app
from daystar.api.routers import days as days_router
from daystar.api.schemas import BundleResponse
from daystar.core.database import get_db, transaction

GOLDEN_BUNDLE_PATH = (
    Path(__file__).resolve().parents[1] / "fixtures" / "bundle" / "golden_bundle_2026-02-27.json"
)
GENERATED_AT = "2026-02-27T18:45:00"
SEEDED_DAY = date(2099, 6, 2)
EMPTY_DAY = date(2099, 6, 3)


def _load_golden_bundle() -> dict:
    bundle = json.loads(GOLDEN_BUNDLE_PATH.read_text())
    bundle["generated_at"] = GENERATED_AT
    return bundle


def _override_db(app, stub):
    def override_get_db():
        yield stub

    app.dependency_overrides[get_db] = override_get_db


def _seed_api_day(day: date) -> None:
    with transaction() as session:
        session.execute(
            "INSERT INTO oura_metrics (day, readiness_score) VALUES (?, ?)",
            (day, 83),
        )
        session.execute(
            "INSERT INTO apple_metrics (day, apple_resting_hr) VALUES (?, ?)",
            (day, 52.0),
        )
        session.execute(
            "INSERT INTO stress_samples (day, sample_ts, zone, source) VALUES (?, ?, ?, ?)",
            (day, datetime(2099, 6, 2, 8, 0), "engaged", "oura_screenshot"),
        )


def _cleanup_api_days(*days: date) -> None:
    placeholders = ", ".join("?" for _ in days)
    with transaction() as session:
        session.execute(
            f"DELETE FROM stress_samples WHERE day IN ({placeholders})",
            days,
        )
        session.execute(
            f"DELETE FROM daily_hr_samples WHERE day IN ({placeholders})",
            days,
        )
        session.execute(
            f"DELETE FROM apple_metrics WHERE day IN ({placeholders})",
            days,
        )
        session.execute(
            f"DELETE FROM oura_metrics WHERE day IN ({placeholders})",
            days,
        )


def test_bundle_response_round_trips_golden_contract():
    golden_bundle = _load_golden_bundle()

    model = BundleResponse.model_validate(golden_bundle)

    assert model.model_dump(mode="json") == golden_bundle


def test_get_day_bundle_returns_full_bundle(client, app, monkeypatch):
    golden_bundle = _load_golden_bundle()
    stub_db = object()

    _override_db(app, stub_db)
    monkeypatch.setattr(
        days_router,
        "build_bundle",
        lambda day, session=None: deepcopy(golden_bundle),
    )

    response = client.get("/days/2026-02-27/bundle")

    assert response.status_code == 200
    assert response.json() == golden_bundle


def test_get_day_bundle_rejects_bad_dates(client, app):
    _override_db(app, object())

    response = client.get("/days/2026-13-99/bundle")

    assert response.status_code == 422


def test_get_day_summary_returns_summary_only(client, app, monkeypatch):
    golden_bundle = _load_golden_bundle()

    _override_db(app, object())
    monkeypatch.setattr(
        days_router,
        "build_bundle",
        lambda day, session=None: deepcopy(golden_bundle),
    )

    response = client.get("/days/2026-02-27/summary")

    assert response.status_code == 200
    assert response.json() == golden_bundle["summary"]


def test_list_days_returns_nested_source_flags(client, app, monkeypatch):
    _override_db(app, object())
    monkeypatch.setattr(
        days_router.queries,
        "fetch_days_with_data",
        lambda db: [
            {"day": date(2026, 2, 26), "oura": True, "apple": False, "stress": False},
            {"day": date(2026, 2, 27), "oura": True, "apple": True, "stress": True},
        ],
    )

    response = client.get("/days")

    assert response.status_code == 200
    assert response.json() == [
        {"date": "2026-02-26", "sources": {"oura": True, "apple": False, "stress": False}},
        {"date": "2026-02-27", "sources": {"oura": True, "apple": True, "stress": True}},
    ]


def test_openapi_exposes_bundle_and_day_schemas(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    body = response.json()
    assert "/days" in body["paths"]
    assert "/days/{day}/bundle" in body["paths"]
    assert "/days/{day}/summary" in body["paths"]
    assert {"BundleResponse", "Summary", "DayIndexEntry"} <= set(body["components"]["schemas"])


def test_operational_errors_map_to_503(client, app):
    def broken_get_db():
        raise mariadb.OperationalError("database unavailable")

    app.dependency_overrides[get_db] = broken_get_db

    response = client.get("/days")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "database": "down",
        "detail": "database unavailable",
    }


def test_programming_errors_fall_through_to_500(app):
    def broken_get_db():
        raise mariadb.ProgrammingError("bad query")

    app.dependency_overrides[get_db] = broken_get_db

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/days")

    assert response.status_code == 500


def _fake_ensure(fetched, sources):
    def _ensure(day, force=False):
        return {
            "day": day.isoformat(),
            "fetched": fetched,
            "sources": sources,
            "errors": {},
        }

    return _ensure


def test_ensure_starts_background_job_and_reports_done(client, monkeypatch):
    jobs_registry._jobs.clear()
    sources = {"oura": True, "apple": False, "stress": False}
    monkeypatch.setattr(days_router, "ensure_day_data", _fake_ensure(["oura"], sources))

    # TestClient runs the BackgroundTask synchronously, so the POST itself
    # reports "running" (captured in the handler) and the follow-up GET is "done".
    post = client.post("/days/2026-02-27/ensure", json={"force": False})
    assert post.status_code == 202
    assert post.json()["status"] == "running"

    status = client.get("/days/2026-02-27/ensure")
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "done"
    assert body["fetched"] == ["oura"]
    assert body["sources"] == sources


def test_ensure_rejects_future_day(client):
    jobs_registry._jobs.clear()
    response = client.post("/days/2999-01-01/ensure", json={"force": False})
    assert response.status_code == 400


def test_ensure_skips_when_job_already_running(client, monkeypatch):
    jobs_registry._jobs.clear()
    jobs_registry.start(date(2026, 2, 27))  # simulate an in-flight job
    called: list[date] = []
    monkeypatch.setattr(
        days_router,
        "ensure_day_data",
        lambda day, force=False: called.append(day) or _fake_ensure([], {})(day),
    )

    response = client.post("/days/2026-02-27/ensure", json={"force": True})

    assert response.status_code == 202
    assert response.json()["status"] == "running"
    assert called == []  # no second job kicked off


def test_ensure_status_is_idle_without_a_job(client):
    jobs_registry._jobs.clear()
    response = client.get("/days/2030-05-05/ensure")
    assert response.status_code == 200
    assert response.json()["status"] == "idle"


@pytest.mark.db
def test_data_endpoints_with_real_database(_db_ready):
    try:
        _cleanup_api_days(SEEDED_DAY, EMPTY_DAY)
        _seed_api_day(SEEDED_DAY)

        app = create_app()
        with TestClient(app) as client:
            days_response = client.get("/days")
            bundle_response = client.get(f"/days/{SEEDED_DAY.isoformat()}/bundle")
            empty_bundle_response = client.get(f"/days/{EMPTY_DAY.isoformat()}/bundle")

        assert days_response.status_code == 200
        assert {
            "date": SEEDED_DAY.isoformat(),
            "sources": {"oura": True, "apple": True, "stress": True},
        } in days_response.json()

        assert bundle_response.status_code == 200
        assert bundle_response.json()["bundle_version"] == "v1"
        assert bundle_response.json()["sources"] == {"oura": True, "apple": True, "stress": True}

        assert empty_bundle_response.status_code == 200
        assert empty_bundle_response.json()["sources"] == {
            "oura": False,
            "apple": False,
            "stress": False,
        }
    finally:
        _cleanup_api_days(SEEDED_DAY, EMPTY_DAY)
