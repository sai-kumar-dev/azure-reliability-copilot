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
            check(client.get("/api/ai/status").json()["local_available"], "AI status")
            order = client.post(
                "/api/orders",
                json={"product_id": "AZ-101", "quantity": 1, "simulate_failure": "none"},
            )
            check(order.status_code == 201 and bool(order.headers["X-Request-ID"]), "order")
            request_id = order.headers["X-Request-ID"]
            for scenario, expected in [
                ("payment_timeout", 504),
                ("inventory_failure", 503),
                ("slow_request", 201),
                ("validation_error", 422),
            ]:
                response = client.post(
                    "/api/orders",
                    json={"product_id": "AZ-101", "quantity": 1, "simulate_failure": scenario},
                )
                check(response.status_code == expected, scenario)
            session = client.get("/api/telemetry/session")
            check(session.status_code == 200 and bool(session.json()["requests"]), "session list")
            check(
                client.get("/api/telemetry/session/summary").status_code == 200, "session summary"
            )
            check(
                client.get(f"/api/telemetry/requests/{request_id}").status_code == 200,
                "request detail",
            )
            local = {"provider": "local", "force_refresh": False}
            check(
                client.post(f"/api/telemetry/requests/{request_id}/analyze", json=local).json()[
                    "generated_by"
                ]
                == "local",
                "local request analysis",
            )
            check(
                client.post("/api/telemetry/session/analyze", json=local).json()["generated_by"]
                == "local",
                "local session analysis",
            )
            check(
                client.get(f"/api/telemetry/requests/{request_id}/export").status_code == 200,
                "request export",
            )
            check(
                client.get("/api/telemetry/export?format=json").status_code == 200,
                "session JSON export",
            )
            check(
                client.get("/api/telemetry/export?format=csv").status_code == 200,
                "session CSV export",
            )
            check(client.get("/api/telemetry/session?status=504").status_code == 200, "filters")
            sample = client.get("/api/incidents/sample")
            check(sample.status_code == 200, "sample incident")
            summary = client.post("/api/incidents/summarize", json=sample.json())
            check(
                summary.status_code == 200 and summary.json()["generated_by"] == "local", "summary"
            )
            reset = client.post("/api/telemetry/session/reset")
            check(
                reset.status_code == 200 and bool(reset.json()["new_session_id"]), "session reset"
            )
        return 0
    except (httpx.HTTPError, AssertionError, KeyError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
