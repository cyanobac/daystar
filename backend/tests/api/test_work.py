from datetime import datetime

import mariadb
import pytest

from daystar.api.routers import work as work_router
from daystar.core.database import get_db, transaction

# ---------------------------------------------------------------------------
# Unit tests (stubbed get_db + monkeypatched query helpers)
# ---------------------------------------------------------------------------


def _override_db(app, stub=None):
    def override_get_db():
        yield stub if stub is not None else object()

    app.dependency_overrides[get_db] = override_get_db


def test_list_work_types_maps_to_dto(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        work_router.work_queries,
        "fetch_work_types",
        lambda db: [
            {"id": 1, "item": "daystar", "details": "Health tracking"},
            {"id": 2, "item": "shopping", "details": None},
        ],
    )

    response = client.get("/work-types")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "daystar", "description": "Health tracking"},
        {"id": 2, "name": "shopping", "description": None},
    ]


def test_list_recent_work_sessions_returns_sessions(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_recent(db, limit, offset):
        captured["limit"] = limit
        captured["offset"] = offset
        return [
            {
                "id": 7,
                "start_ts": datetime(2026, 6, 19, 14, 30),
                "end_ts": datetime(2026, 6, 19, 15, 15),
                "details": "planning",
                "type_id": 1,
                "work_type": "daystar",
                "work_type_description": "Health tracking",
            }
        ]

    monkeypatch.setattr(work_router.work_queries, "fetch_recent_work_sessions", fake_recent)

    response = client.get("/work-sessions?limit=25&offset=50")

    assert response.status_code == 200
    assert captured == {"limit": 25, "offset": 50}
    body = response.json()
    assert body[0]["id"] == 7
    assert body[0]["work_type"] == {
        "id": 1,
        "name": "daystar",
        "description": "Health tracking",
    }


def test_get_open_work_session_returns_the_open_one(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        work_router.work_queries,
        "fetch_open_work_session",
        lambda db: {
            "id": 9,
            "start_ts": datetime(2026, 6, 19, 18, 0),
            "end_ts": None,
            "details": "in progress",
            "type_id": 1,
            "work_type": "daystar",
            "work_type_description": None,
        },
    )

    response = client.get("/work-sessions/open")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 9
    assert body["end"] is None
    assert body["work_type"]["name"] == "daystar"


def test_get_open_work_session_returns_null_when_none(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(work_router.work_queries, "fetch_open_work_session", lambda db: None)

    response = client.get("/work-sessions/open")

    assert response.status_code == 200
    assert response.json() is None


def test_create_work_session_returns_201(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(work_router.work_queries, "insert_work_session", lambda db, *a, **k: 42)
    monkeypatch.setattr(
        work_router.work_queries,
        "fetch_work_session_by_id",
        lambda db, work_session_id: {
            "id": work_session_id,
            "start_ts": datetime(2026, 6, 19, 14, 30),
            "end_ts": datetime(2026, 6, 19, 15, 15),
            "details": None,
            "type_id": 1,
            "work_type": "daystar",
            "work_type_description": "Health tracking",
        },
    )

    response = client.post(
        "/work-sessions",
        json={
            "start_ts": "2026-06-19T14:30:00",
            "end_ts": "2026-06-19T15:15:00",
            "type_id": 1,
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == 42
    assert response.json()["work_type"]["name"] == "daystar"


def test_create_open_session_allows_null_end(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_insert(db, start_ts, end_ts, type_id, details):
        captured["end_ts"] = end_ts
        return 1

    monkeypatch.setattr(work_router.work_queries, "insert_work_session", fake_insert)
    monkeypatch.setattr(
        work_router.work_queries,
        "fetch_work_session_by_id",
        lambda db, work_session_id: {
            "id": work_session_id,
            "start_ts": datetime(2026, 6, 19, 14, 30),
            "end_ts": None,
            "details": None,
            "type_id": 1,
            "work_type": "daystar",
            "work_type_description": None,
        },
    )

    response = client.post(
        "/work-sessions",
        json={"start_ts": "2026-06-19T14:30:00", "type_id": 1},
    )

    assert response.status_code == 201
    assert captured["end_ts"] is None
    assert response.json()["end"] is None


def test_create_work_session_bad_type_id_maps_to_400(client, app, monkeypatch):
    _override_db(app)

    def raise_integrity(db, *a, **k):
        raise mariadb.IntegrityError("FK violation")

    monkeypatch.setattr(work_router.work_queries, "insert_work_session", raise_integrity)

    response = client.post(
        "/work-sessions",
        json={"start_ts": "2026-06-19T14:30:00", "type_id": 999},
    )

    assert response.status_code == 400


def test_update_work_session_returns_updated_row(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_update(db, work_session_id, start_ts, end_ts, type_id, details):
        captured.update(id=work_session_id, type_id=type_id, details=details)
        return {
            "id": work_session_id,
            "start_ts": datetime(2026, 6, 19, 9, 0),
            "end_ts": datetime(2026, 6, 19, 10, 0),
            "details": "updated",
            "type_id": 2,
            "work_type": "shopping",
            "work_type_description": None,
        }

    monkeypatch.setattr(work_router.work_queries, "update_work_session", fake_update)

    response = client.put(
        "/work-sessions/7",
        json={
            "start_ts": "2026-06-19T09:00:00",
            "end_ts": "2026-06-19T10:00:00",
            "type_id": 2,
            "details": "updated",
        },
    )

    assert response.status_code == 200
    assert captured["id"] == 7
    assert captured["type_id"] == 2
    assert response.json()["work_type"]["name"] == "shopping"


def test_update_missing_work_session_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(work_router.work_queries, "update_work_session", lambda db, *a, **k: None)

    response = client.put(
        "/work-sessions/999",
        json={"start_ts": "2026-06-19T09:00:00", "type_id": 1},
    )

    assert response.status_code == 404


def test_update_work_session_bad_type_id_maps_to_400(client, app, monkeypatch):
    _override_db(app)

    def raise_integrity(db, *a, **k):
        raise mariadb.IntegrityError("FK violation")

    monkeypatch.setattr(work_router.work_queries, "update_work_session", raise_integrity)

    response = client.put(
        "/work-sessions/7",
        json={"start_ts": "2026-06-19T09:00:00", "type_id": 999},
    )

    assert response.status_code == 400


def test_delete_work_session_returns_204(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(work_router.work_queries, "delete_work_session", lambda db, wid: 1)

    response = client.delete("/work-sessions/5")

    assert response.status_code == 204


def test_delete_missing_work_session_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(work_router.work_queries, "delete_work_session", lambda db, wid: 0)

    response = client.delete("/work-sessions/5")

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DB round-trip
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_work_sessions_crud_round_trip(_db_ready, client, app):
    from daystar.api import work_queries

    type_id = None
    created_id = None
    try:
        with transaction() as session:
            with session.connection.cursor() as cur:
                cur.execute(
                    "INSERT INTO work_types (item, details) VALUES (?, ?)",
                    ("ztest-work", "round-trip type"),
                )
                type_id = cur.lastrowid

        # work-types listing includes the seeded row
        types_response = client.get("/work-types")
        assert types_response.status_code == 200
        seeded = [t for t in types_response.json() if t["id"] == type_id]
        assert seeded and seeded[0]["name"] == "ztest-work"

        # create
        create_response = client.post(
            "/work-sessions",
            json={
                "start_ts": "2099-06-02T14:30:00",
                "end_ts": "2099-06-02T15:15:00",
                "type_id": type_id,
                "details": "round-trip",
            },
        )
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]
        assert create_response.json()["work_type"]["name"] == "ztest-work"

        # list shows it (newest first)
        list_response = client.get("/work-sessions?limit=50&offset=0")
        assert list_response.status_code == 200
        assert any(w["id"] == created_id for w in list_response.json())

        # update in place
        update_response = client.put(
            f"/work-sessions/{created_id}",
            json={
                "start_ts": "2099-06-02T14:30:00",
                "end_ts": "2099-06-02T16:00:00",
                "type_id": type_id,
                "details": "edited",
            },
        )
        assert update_response.status_code == 200
        assert update_response.json()["details"] == "edited"

        # open-session flow: create one with no end, then GET /open sees it
        open_response = client.post(
            "/work-sessions",
            json={"start_ts": "2099-06-03T09:00:00", "type_id": type_id},
        )
        assert open_response.status_code == 201
        open_id = open_response.json()["id"]
        assert open_response.json()["end"] is None

        get_open = client.get("/work-sessions/open")
        assert get_open.status_code == 200
        assert get_open.json() is not None
        assert get_open.json()["id"] == open_id

        # completing it (set an end) clears the open session
        client.put(
            f"/work-sessions/{open_id}",
            json={
                "start_ts": "2099-06-03T09:00:00",
                "end_ts": "2099-06-03T10:00:00",
                "type_id": type_id,
            },
        )
        client.delete(f"/work-sessions/{open_id}")

        # delete
        delete_response = client.delete(f"/work-sessions/{created_id}")
        assert delete_response.status_code == 204

        with transaction() as session:
            assert work_queries.fetch_work_session_by_id(session, created_id) is None
        created_id = None
    finally:
        with transaction() as session:
            if created_id is not None:
                session.execute("DELETE FROM work_sessions WHERE id = ?", (created_id,))
            if type_id is not None:
                session.execute("DELETE FROM work_sessions WHERE type_id = ?", (type_id,))
                session.execute("DELETE FROM work_types WHERE id = ?", (type_id,))
