from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from jobpipeline.db import engine
from jobpipeline.main import app


def test_database_health():
    with TestClient(app) as client:
        response = client.get("/health/db")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "database": "connected",
        }


def test_database_unavailable(monkeypatch, caplog):
    def fake_connect(self):
        raise OSError("Simulated database failure")

    monkeypatch.setattr(
        type(engine),
        "connect",
        fake_connect,
    )
    with TestClient(app) as client:
        response = client.get("/health/db")
        assert response.status_code == 503
        assert response.json() == {"detail": "Database unavailable"}
        assert "Database health check failed" in caplog.text
        assert "OSError: Simulated database failure" in caplog.text


def test_unexpected_database_response(monkeypatch):
    fake_connection = MagicMock()
    fake_connection.scalar = AsyncMock(return_value=0)
    fake_context = MagicMock()
    fake_context.__aenter__ = AsyncMock(return_value=fake_connection)
    fake_context.__aexit__ = AsyncMock(return_value=False)

    def fake_connect(self):
        return fake_context

    monkeypatch.setattr(
        type(engine),
        "connect",
        fake_connect,
    )
    with TestClient(app) as client:
        response = client.get("/health/db")
        assert response.status_code == 503
        assert response.json() == {"detail": "Unexpected database response"}
