from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.sanitizer import sanitize
from app.telemetry_store import SessionTelemetryStore, percentile


def create_order(client: TestClient, scenario: str = "none") -> object:
    return client.post(
        "/api/orders", json={"product_id": "AZ-101", "quantity": 1, "simulate_failure": scenario}
    )


@pytest.mark.parametrize(
    "scenario,status,event",
    [
        ("none", 201, "order_processing_completed"),
        ("payment_timeout", 504, "payment_timeout_simulated"),
        ("inventory_failure", 503, "inventory_failure_simulated"),
        ("slow_request", 201, "slow_request_simulated"),
        ("validation_error", 422, "validation_error_simulated"),
    ],
)
def test_business_events_correlate(
    client: TestClient, scenario: str, status: int, event: str
) -> None:
    response = create_order(client, scenario)
    request_id = response.headers["X-Request-ID"]
    detail = client.get(f"/api/telemetry/requests/{request_id}").json()
    assert response.status_code == status
    assert event in [item["event_name"] for item in detail["events"]]
    assert all(item["request_id"] == request_id for item in detail["events"])


@pytest.mark.parametrize(
    ("values", "p", "expected"),
    [([], 95, 0), ([7], 95, 7), ([1, 2, 3, 4], 50, 2), ([1, 2, 3, 4], 95, 4)],
)
def test_percentiles(values: list[float], p: int, expected: float) -> None:
    assert percentile(values, p) == expected


def test_store_bounds_and_reset() -> None:
    store = SessionTelemetryStore(2, 2)
    old = store.session_id
    for index in range(4):
        request_id = str(index)
        store.record("request_started", request_id, "started")
        store.finish(request_id, datetime.now(UTC), "GET", f"/{index}", 200, index)
    assert len(store.events) == 2
    assert [row.request_id for row in store.list_requests()] == ["3", "2"]
    previous, new = store.reset()
    assert previous == old and new != old and not store.requests


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "passwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "connection_string",
        "client_secret",
        "private_key",
        "tenant_id",
        "subscription_id",
    ],
)
def test_sanitizer_redacts_sensitive_keys(key: str) -> None:
    assert sanitize({key: "danger"})[key] == "[REDACTED]"


def test_sanitizer_redacts_credential_values() -> None:
    assert sanitize("Bearer abcdef") == "[REDACTED]"
    assert sanitize("InstrumentationKey=abc") == "[REDACTED]"


def test_session_filters(client: TestClient) -> None:
    create_order(client, "none")
    create_order(client, "inventory_failure")
    assert client.get("/api/telemetry/session?status=503").json()["total_matching_count"] == 1
    assert client.get("/api/telemetry/session?success=true").json()["total_matching_count"] >= 1
    assert (
        client.get("/api/telemetry/session?failure_type=inventory_failure").json()[
            "total_matching_count"
        ]
        == 1
    )


def test_local_request_analysis(client: TestClient) -> None:
    response = create_order(client, "payment_timeout")
    result = client.post(
        f"/api/telemetry/requests/{response.headers['X-Request-ID']}/analyze",
        json={"provider": "local", "force_refresh": False},
    )
    assert result.status_code == 200
    assert result.json()["generated_by"] == "local"
    assert "payment_timeout" in result.json()["evidence"][1]


def test_missing_request_analysis(client: TestClient) -> None:
    response = client.post("/api/telemetry/requests/missing/analyze", json={"provider": "local"})
    assert response.status_code == 404
    assert response.json()["request_id"]


def test_local_session_analysis(client: TestClient) -> None:
    create_order(client)
    response = client.post("/api/telemetry/session/analyze", json={"provider": "local"})
    assert response.status_code == 200
    assert response.json()["attempted_providers"] == ["local"]


def test_favicon(client: TestClient) -> None:
    assert client.get("/favicon.ico").status_code == 204


def test_request_export(client: TestClient) -> None:
    created = create_order(client)
    request_id = created.headers["X-Request-ID"]
    response = client.get(f"/api/telemetry/requests/{request_id}/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "reliability-request-" in response.headers["content-disposition"]
    assert response.json()["request"]["request_id"] == request_id


def test_unknown_request_export(client: TestClient) -> None:
    assert client.get("/api/telemetry/requests/missing/export").status_code == 404
