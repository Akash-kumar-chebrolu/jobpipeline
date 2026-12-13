from fastapi.testclient import TestClient

from main import app


def test_database_health():
    with TestClient(app) as client:
        response = client.get("/health/db")
        assert response.status_code == 503
        assert response.json() == {
            "status": "Not ok",
            "database": "Not connected",
        }
