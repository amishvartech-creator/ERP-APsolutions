from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_root_health_returns_ok_and_security_headers():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in response.headers


def test_v1_health_returns_service_metadata():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "ERP.APsolutions"
    assert payload["version"] == "1.0.0"
