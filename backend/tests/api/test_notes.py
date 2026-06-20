from datetime import datetime

import pytest

from daystar.api.routers import notes as notes_router
from daystar.core.database import get_db, transaction

# ---------------------------------------------------------------------------
# Unit tests (stubbed get_db + monkeypatched query helpers)
# ---------------------------------------------------------------------------


def _override_db(app, stub=None):
    def override_get_db():
        yield stub if stub is not None else object()

    app.dependency_overrides[get_db] = override_get_db


def test_list_recent_notes_returns_notes(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_recent(db, limit, offset):
        captured["limit"] = limit
        captured["offset"] = offset
        return [
            {
                "id": 7,
                "ts": datetime(2026, 6, 19, 9, 0),
                "note_id": 3,
                "note_type": 0,
                "note": "slept poorly",
            }
        ]

    monkeypatch.setattr(notes_router.notes_queries, "fetch_recent_notes", fake_recent)

    response = client.get("/notes?limit=25&offset=50")

    assert response.status_code == 200
    assert captured == {"limit": 25, "offset": 50}
    body = response.json()
    assert body[0]["id"] == 7
    assert body[0]["note_type"] == "day"  # TINYINT 0 mapped to its label
    assert body[0]["text"] == "slept poorly"


def test_create_note_returns_201_and_maps_label(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_insert(db, ts, content, note_type):
        captured.update(content=content, note_type=note_type)
        return 42

    monkeypatch.setattr(notes_router.notes_queries, "insert_note", fake_insert)
    monkeypatch.setattr(
        notes_router.notes_queries,
        "fetch_note_by_id",
        lambda db, note_id: {
            "id": note_id,
            "ts": datetime(2026, 6, 19, 9, 0),
            "note_id": 3,
            "note_type": 1,
            "note": "weekly review",
        },
    )

    response = client.post(
        "/notes",
        json={"ts": "2026-06-19T09:00:00", "note_type": "week", "content": "weekly review"},
    )

    assert response.status_code == 201
    assert captured["content"] == "weekly review"
    assert captured["note_type"] == 1  # "week" mapped to its TINYINT
    assert response.json()["id"] == 42
    assert response.json()["note_type"] == "week"


def test_create_note_bad_note_type_is_422(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "insert_note", lambda db, *a, **k: 1)

    response = client.post(
        "/notes",
        json={"ts": "2026-06-19T09:00:00", "note_type": "decade", "content": "x"},
    )

    assert response.status_code == 422


def test_create_note_over_length_content_is_422(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "insert_note", lambda db, *a, **k: 1)

    response = client.post(
        "/notes",
        json={"ts": "2026-06-19T09:00:00", "note_type": "day", "content": "x" * 241},
    )

    assert response.status_code == 422


def test_create_note_empty_content_is_422(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "insert_note", lambda db, *a, **k: 1)

    response = client.post(
        "/notes",
        json={"ts": "2026-06-19T09:00:00", "note_type": "day", "content": ""},
    )

    assert response.status_code == 422


def test_update_note_returns_updated_row(client, app, monkeypatch):
    _override_db(app)
    captured = {}

    def fake_update(db, note_id, ts, content, note_type):
        captured.update(id=note_id, content=content, note_type=note_type)
        return {
            "id": note_id,
            "ts": datetime(2026, 6, 19, 10, 0),
            "note_id": 3,
            "note_type": 2,
            "note": "month in review",
        }

    monkeypatch.setattr(notes_router.notes_queries, "update_note", fake_update)

    response = client.put(
        "/notes/7",
        json={"ts": "2026-06-19T10:00:00", "note_type": "month", "content": "month in review"},
    )

    assert response.status_code == 200
    assert captured["id"] == 7
    assert captured["note_type"] == 2
    assert response.json()["text"] == "month in review"
    assert response.json()["note_type"] == "month"


def test_update_missing_note_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "update_note", lambda db, *a, **k: None)

    response = client.put(
        "/notes/999",
        json={"ts": "2026-06-19T10:00:00", "note_type": "day", "content": "x"},
    )

    assert response.status_code == 404


def test_delete_note_returns_204(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "delete_note", lambda db, nid: 1)

    response = client.delete("/notes/5")

    assert response.status_code == 204


def test_delete_missing_note_returns_404(client, app, monkeypatch):
    _override_db(app)
    monkeypatch.setattr(notes_router.notes_queries, "delete_note", lambda db, nid: 0)

    response = client.delete("/notes/5")

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DB round-trip
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_notes_crud_round_trip(_db_ready, client, app):
    from daystar.api import notes_queries

    created_id = None
    content_id = None
    try:
        # create — makes one note_content row + one notes row
        create_response = client.post(
            "/notes",
            json={"ts": "2099-06-02T09:00:00", "note_type": "day", "content": "round-trip"},
        )
        assert create_response.status_code == 201
        created = create_response.json()
        created_id = created["id"]
        content_id = created["note_id"]
        assert created["note_type"] == "day"
        assert created["text"] == "round-trip"

        # the note_content body row exists
        with transaction() as session:
            row = session.query(
                "SELECT content FROM note_content WHERE id = ?", (content_id,), fetch="one"
            )
            assert row is not None and row["content"] == "round-trip"

        # list shows it (newest first)
        list_response = client.get("/notes?limit=50&offset=0")
        assert list_response.status_code == 200
        assert any(n["id"] == created_id for n in list_response.json())

        # update in place (body + type)
        update_response = client.put(
            f"/notes/{created_id}",
            json={"ts": "2099-06-02T10:00:00", "note_type": "week", "content": "edited"},
        )
        assert update_response.status_code == 200
        assert update_response.json()["text"] == "edited"
        assert update_response.json()["note_type"] == "week"

        # delete — removes the note AND its owned content row (no orphan)
        delete_response = client.delete(f"/notes/{created_id}")
        assert delete_response.status_code == 204
        with transaction() as session:
            assert notes_queries.fetch_note_by_id(session, created_id) is None
            orphan = session.query(
                "SELECT id FROM note_content WHERE id = ?", (content_id,), fetch="one"
            )
            assert orphan is None
        created_id = None
        content_id = None
    finally:
        with transaction() as session:
            if created_id is not None:
                session.execute("DELETE FROM notes WHERE id = ?", (created_id,))
            if content_id is not None:
                session.execute("DELETE FROM note_content WHERE id = ?", (content_id,))
