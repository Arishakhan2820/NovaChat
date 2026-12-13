from fastapi.testclient import TestClient


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["app"] == "NovaChat"
    assert body["environment"] == "testing"


def test_openapi_docs_available(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
