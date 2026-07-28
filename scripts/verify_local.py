"""Verify a running local instance using its public API."""

import sys

import httpx


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print(f"PASS: {label}")


def main() -> int:
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as client:
            check(client.get("/health/live").json()["status"] == "alive", "liveness")
            check(client.get("/health/ready").json()["status"] == "ready", "readiness")
            order = client.post(
                "/api/orders",
                json={"product_id": "AZ-101", "quantity": 1, "simulate_failure": "none"},
            )
            check(order.status_code == 201 and bool(order.headers["X-Request-ID"]), "order")
            failure = client.post(
                "/api/orders",
                json={
                    "product_id": "AZ-101",
                    "quantity": 1,
                    "simulate_failure": "inventory_failure",
                },
            )
            check(failure.status_code == 503 and bool(failure.json()["request_id"]), "failure")
            sample = client.get("/api/incidents/sample")
            check(sample.status_code == 200, "sample incident")
            summary = client.post("/api/incidents/summarize", json=sample.json())
            check(
                summary.status_code == 200 and summary.json()["generated_by"] == "local", "summary"
            )
        return 0
    except (httpx.HTTPError, AssertionError, KeyError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
