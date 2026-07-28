import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("simulation", "expected"),
    [
        ("none", 201),
        ("slow_request", 201),
        ("payment_timeout", 504),
        ("inventory_failure", 503),
        ("validation_error", 422),
    ],
)
def test_all_order_scenarios(client: TestClient, simulation: str, expected: int) -> None:
    response = client.post(
        "/api/orders",
        json={"product_id": "AZ-101", "quantity": 2, "simulate_failure": simulation},
    )
    assert response.status_code == expected
    assert response.headers["X-Request-ID"]
    if expected == 201:
        assert response.json()["status"] == "accepted"
    else:
        assert response.json()["request_id"] == response.headers["X-Request-ID"]
        assert set(response.json()) == {
            "type",
            "title",
            "status",
            "detail",
            "instance",
            "request_id",
        }


def test_schema_validation_uses_problem_details(client: TestClient) -> None:
    response = client.post("/api/orders", json={"product_id": "", "quantity": 100})
    assert response.status_code == 422
    assert response.json()["request_id"]
