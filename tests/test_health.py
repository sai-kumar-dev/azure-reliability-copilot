from fastapi.testclient import TestClient


def test_dashboard_and_assets_load(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_health_and_safe_info(client: TestClient) -> None:
    live = client.get("/health/live")
    assert live.json()["status"] == "alive"
    ready = client.get("/health/ready").json()
    assert ready["status"] == "ready"
    assert ready["checks"]["azure_monitor"] == "disabled"
    info = client.get("/api/info").json()
    assert "connection_string" not in str(info)
