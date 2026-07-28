import json

from fastapi.testclient import TestClient


def order(client: TestClient, scenario: str) -> object:
    return client.post(
        "/api/orders", json={"product_id": "AZ-101", "quantity": 1, "simulate_failure": scenario}
    )


def test_polling_does_not_change_business_metrics_or_revision(client: TestClient) -> None:
    client.post("/api/telemetry/session/reset")
    before = client.get("/api/telemetry/session").json()
    for _ in range(4):
        client.get("/api/telemetry/session")
        client.get("/api/telemetry/session/summary")
        client.get("/api/ai/status")
    after = client.get("/api/telemetry/session").json()
    assert before["total_matching_count"] == after["total_matching_count"] == 0
    assert before["business_revision"] == after["business_revision"] == 0
    exported = client.get("/api/telemetry/export?format=json").json()
    assert all(row["category"] == "business" for row in exported["requests"])


def test_internal_requests_are_optional_and_not_analyzable(client: TestClient) -> None:
    client.post("/api/telemetry/session/reset")
    client.get("/api/ai/status")
    hidden = client.get("/api/telemetry/session").json()
    visible = client.get("/api/telemetry/session?include_internal=true").json()
    assert hidden["total_matching_count"] == 0
    internal = next(row for row in visible["requests"] if row["category"] == "ai_control")
    response = client.post(
        f"/api/telemetry/requests/{internal['request_id']}/analyze",
        json={"provider": "auto", "force_refresh": True},
    )
    assert response.status_code == 422
    assert response.json()["title"] == "Request is not eligible for AI analysis"


def test_validation_failure_is_canonical_everywhere(client: TestClient) -> None:
    response = order(client, "validation_error")
    request_id = response.headers["X-Request-ID"]
    detail = client.get(f"/api/telemetry/requests/{request_id}").json()
    serialized = json.dumps(detail)
    assert detail["request"]["failure_type"] == "validation_error"
    assert "controlled_validation" not in serialized


def test_reliability_metrics_separate_client_server_and_slow(client: TestClient) -> None:
    client.post("/api/telemetry/session/reset")
    order(client, "validation_error")
    order(client, "slow_request")
    first = client.get("/api/telemetry/session/summary").json()
    assert first["total_business_requests"] == 2
    assert first["client_error_requests"] == 1
    assert first["server_error_requests"] == 0
    assert first["server_error_rate_percentage"] == 0
    assert first["slow_successful_requests"] == 1
    assert first["dominant_server_failure"] == "none"
    order(client, "payment_timeout")
    order(client, "inventory_failure")
    final = client.get("/api/telemetry/session/summary").json()
    assert final["server_error_requests"] == 2
    assert final["server_error_rate_percentage"] == 50
    assert final["dominant_server_failure"] in {"payment_timeout", "inventory_failure"}


def test_session_and_request_analysis_contracts_do_not_collide(client: TestClient) -> None:
    created = order(client, "none")
    request_id = created.headers["X-Request-ID"]
    selection = {"provider": "local", "force_refresh": False}
    session = client.post("/api/telemetry/session/analyze", json=selection).json()
    request = client.post(f"/api/telemetry/requests/{request_id}/analyze", json=selection).json()
    assert {
        "health_assessment",
        "executive_summary",
        "key_findings",
        "dominant_failure_pattern",
        "latency_findings",
        "affected_routes",
        "prioritized_actions",
    } <= session.keys()
    assert "overview" not in session and "outcome" not in session
    assert {"overview", "outcome", "probable_cause", "latency_assessment"} <= request.keys()
    assert "health_assessment" not in request and "executive_summary" not in request
    assert "status_code=unknown" not in json.dumps(session)


def test_polling_does_not_invalidate_session_analysis_cache(client: TestClient) -> None:
    order(client, "none")
    selection = {"provider": "local", "force_refresh": False}
    first = client.post("/api/telemetry/session/analyze", json=selection).json()
    for _ in range(3):
        client.get("/api/telemetry/session")
        client.get("/api/telemetry/session/summary")
    second = client.post("/api/telemetry/session/analyze", json=selection).json()
    assert first == second
