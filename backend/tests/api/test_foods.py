from datetime import datetime

import mariadb
import pytest

from daystar.api.routers import foods as foods_router
from daystar.core.database import get_db, transaction

# ---------------------------------------------------------------------------
# Unit tests (stubbed get_db + monkeypatched query helpers)
# ---------------------------------------------------------------------------


def _override_db(app, stub=None):
    def override_get_db():
        yield stub if stub is not None else object()

    app.dependency_overrides[get_db] = override_get_db


def test_list_food_types_maps_to_dto(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        foods_router.foods_queries,
        "fetch_food_types",
        lambda db: [
            {
                "id": 1,
                "food_name": "Coffee",
                "food_type": "beverage",
                "qualifiers": "black",
                "score": -1,
            },
            {"id": 2, "food_name": "Egg", "food_type": "breakfast", "qualifiers": None, "score": 1},
        ],
    )

    response = client.get("/food-types")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "Coffee", "type": "beverage", "qualifiers": "black", "score": -1},
        {"id": 2, "name": "Egg", "type": "breakfast", "qualifiers": None, "score": 1},
    ]


def test_list_recent_foods_returns_food_events(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_recent(db, limit, offset):
        captured["limit"] = limit
        captured["offset"] = offset
        return [
            {
                "id": 7,
                "start_ts": datetime(2026, 6, 19, 8, 30),
                "end_ts": None,
                "food_id": 1,
                "qty": 2,
                "details": "black",
                "food_name": "Coffee",
                "food_type": "beverage",
                "qualifiers": "black",
                "score": -1,
            }
        ]

    monkeypatch.setattr(foods_router.foods_queries, "fetch_recent_foods", fake_recent)

    response = client.get("/foods?limit=25&offset=50")

    assert response.status_code == 200
    assert captured == {"limit": 25, "offset": 50}
    body = response.json()
    assert body[0]["id"] == 7
    assert body[0]["food"] == {
        "id": 1,
        "name": "Coffee",
        "type": "beverage",
        "qualifiers": "black",
        "score": -1,
    }


def test_create_food_returns_201_with_created_row(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(foods_router.foods_queries, "insert_food", lambda db, *a, **k: 42)
    monkeypatch.setattr(
        foods_router.foods_queries,
        "fetch_food_by_id",
        lambda db, food_event_id: {
            "id": food_event_id,
            "start_ts": datetime(2026, 6, 19, 8, 30),
            "end_ts": None,
            "food_id": 1,
            "qty": 2,
            "details": None,
            "food_name": "Coffee",
            "food_type": "beverage",
            "qualifiers": None,
            "score": 0,
        },
    )

    response = client.post(
        "/foods",
        json={"start_ts": "2026-06-19T08:30:00", "food_id": 1, "qty": 2},
    )

    assert response.status_code == 201
    assert response.json()["id"] == 42
    assert response.json()["food"]["name"] == "Coffee"


def test_create_food_bad_food_id_maps_to_400(client, app, monkeypatch):
    _override_db(app)

    def raise_integrity(db, *a, **k):
        raise mariadb.IntegrityError("FK violation")

    monkeypatch.setattr(foods_router.foods_queries, "insert_food", raise_integrity)

    response = client.post(
        "/foods",
        json={"start_ts": "2026-06-19T08:30:00", "food_id": 999, "qty": 1},
    )

    assert response.status_code == 400


def test_update_food_returns_updated_row(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        foods_router.foods_queries,
        "fetch_food_by_id",
        lambda db, food_event_id: {
            "id": food_event_id,
            "start_ts": datetime(2026, 6, 19, 9, 0),
            "end_ts": None,
            "food_id": 3,
            "qty": 4,
            "details": "updated",
            "food_name": "Egg",
            "food_type": "breakfast",
            "qualifiers": None,
            "score": 1,
        },
    )
    captured = {}

    def fake_update(db, food_event_id, start_ts, food_id, qty, details):
        captured.update(
            id=food_event_id, start_ts=start_ts, food_id=food_id, qty=qty, details=details
        )
        return 1

    monkeypatch.setattr(foods_router.foods_queries, "update_food", fake_update)

    response = client.put(
        "/foods/7",
        json={"start_ts": "2026-06-19T09:00:00", "food_id": 3, "qty": 4, "details": "updated"},
    )

    assert response.status_code == 200
    assert captured["id"] == 7
    assert captured["food_id"] == 3
    body = response.json()
    assert body["qty"] == 4
    assert body["food"]["name"] == "Egg"


def test_update_missing_food_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        foods_router.foods_queries, "fetch_food_by_id", lambda db, food_event_id: None
    )

    response = client.put(
        "/foods/999",
        json={"start_ts": "2026-06-19T09:00:00", "food_id": 3, "qty": 1},
    )

    assert response.status_code == 404


def test_update_food_bad_food_id_maps_to_400(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(
        foods_router.foods_queries,
        "fetch_food_by_id",
        lambda db, food_event_id: {"id": food_event_id},
    )

    def raise_integrity(db, *a, **k):
        raise mariadb.IntegrityError("FK violation")

    monkeypatch.setattr(foods_router.foods_queries, "update_food", raise_integrity)

    response = client.put(
        "/foods/7",
        json={"start_ts": "2026-06-19T09:00:00", "food_id": 999, "qty": 1},
    )

    assert response.status_code == 400


def test_delete_food_returns_204(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(foods_router.foods_queries, "delete_food", lambda db, fid: 1)

    response = client.delete("/foods/5")

    assert response.status_code == 204


def test_delete_missing_food_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(foods_router.foods_queries, "delete_food", lambda db, fid: 0)

    response = client.delete("/foods/5")

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DB round-trip
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_foods_crud_round_trip(_db_ready, client, app):
    from daystar.api import foods_queries

    food_type_id = None
    created_id = None
    try:
        with transaction() as session:
            with session.connection.cursor() as cur:
                cur.execute(
                    "INSERT INTO food_types (food_name, food_type, score) VALUES (?, ?, ?)",
                    ("TestFood", "ztest", -1),
                )
                food_type_id = cur.lastrowid

        # food-types listing includes the seeded row
        types_response = client.get("/food-types")
        assert types_response.status_code == 200
        seeded = [t for t in types_response.json() if t["id"] == food_type_id]
        assert seeded and seeded[0]["score"] == -1  # signed-TINYINT cast holds

        # create
        create_response = client.post(
            "/foods",
            json={
                "start_ts": "2099-06-02T08:30:00",
                "food_id": food_type_id,
                "qty": 3,
                "details": "round-trip",
            },
        )
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]
        assert create_response.json()["food"]["name"] == "TestFood"

        # list shows it (newest first)
        list_response = client.get("/foods?limit=50&offset=0")
        assert list_response.status_code == 200
        assert any(f["id"] == created_id for f in list_response.json())

        # update in place
        update_response = client.put(
            f"/foods/{created_id}",
            json={
                "start_ts": "2099-06-02T09:15:00",
                "food_id": food_type_id,
                "qty": 5,
                "details": "edited",
            },
        )
        assert update_response.status_code == 200
        assert update_response.json()["qty"] == 5
        assert update_response.json()["details"] == "edited"

        # delete
        delete_response = client.delete(f"/foods/{created_id}")
        assert delete_response.status_code == 204

        with transaction() as session:
            assert foods_queries.fetch_food_by_id(session, created_id) is None
        created_id = None
    finally:
        with transaction() as session:
            if created_id is not None:
                session.execute("DELETE FROM foods WHERE id = ?", (created_id,))
            if food_type_id is not None:
                session.execute("DELETE FROM foods WHERE food_id = ?", (food_type_id,))
                session.execute("DELETE FROM food_types WHERE id = ?", (food_type_id,))
