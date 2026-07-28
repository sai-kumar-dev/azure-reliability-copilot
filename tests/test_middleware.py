from fastapi.testclient import TestClient


def test_valid_request_id_is_preserved(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "demo-123"})
    assert response.headers["X-Request-ID"] == "demo-123"


def test_unsafe_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "bad value\r\n"})
    assert response.headers["X-Request-ID"] != "bad value\r\n"
    assert len(response.headers["X-Request-ID"]) == 36
