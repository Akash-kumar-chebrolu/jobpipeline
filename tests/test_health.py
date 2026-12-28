from fastapi.testclient import TestClient

from jobpipeline.main import app

client = TestClient(app)


def test_docs():
    assert client.get("/docs").status_code == 200


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
