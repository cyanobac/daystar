import mariadb
import pytest
from fastapi.testclient import TestClient

from daystar.api.version import app_version
from daystar.core.database import get_db


class StubDbSession:
    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def query(self, sql, *, fetch="all", dictionary=True):
        self.calls.append((sql, fetch))
        return {"ok": 1}


def test_health_returns_ok_with_overridden_db(client, app):
    stub_db = StubDbSession()

    def override_get_db():
        yield stub_db

    app.dependency_overrides[get_db] = override_get_db

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up", "version": app_version()}
    assert stub_db.calls == [("SELECT 1", "one")]


def test_health_returns_503_when_dependency_raises(client, app):
    def broken_get_db():
        raise mariadb.OperationalError("database unavailable")

    app.dependency_overrides[get_db] = broken_get_db

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "database": "down",
        "detail": "database unavailable",
    }


def test_openapi_exposes_health_route(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    body = response.json()
    assert "/health" in body["paths"]
    assert "HealthResponse" in body["components"]["schemas"]


@pytest.mark.db
def test_health_with_real_database(_db_ready):
    from daystar.api.main import create_app

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"] == "up"
