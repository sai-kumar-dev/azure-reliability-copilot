from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def payload() -> dict[str, object]:
    now = datetime.now(UTC)
    return {
        "period_start": (now - timedelta(minutes=10)).isoformat(),
        "period_end": now.isoformat(),
        "service": "order-api",
        "total_requests": 40,
        "failed_requests": 8,
        "p95_latency_ms": 1850,
        "dominant_failure": "payment_timeout",
        "affected_operation": "POST /api/orders",
        "evidence": ["Eight 504 responses.", "Payment timeout was dominant."],
        "cause_confirmed": False,
    }


def test_sample_and_local_summary(client: TestClient) -> None:
    sample = client.get("/api/incidents/sample")
    assert sample.status_code == 200
    response = client.post("/api/incidents/summarize", json=sample.json())
    assert response.status_code == 200
    body = response.json()
    assert body["generated_by"] == "local"
    assert body["confidence"] == "medium"
    assert "probable cause" in body["probable_cause"]


def test_inconsistent_incident_rejected(client: TestClient) -> None:
    data = payload()
    data["failed_requests"] = 41
    assert client.post("/api/incidents/summarize", json=data).status_code == 422
