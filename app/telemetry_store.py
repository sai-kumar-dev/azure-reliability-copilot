from collections import Counter, deque
from datetime import UTC, datetime
from threading import RLock
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class TelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(default_factory=lambda: uuid4().hex)
    session_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    event_name: str
    request_id: str
    severity: str = "INFO"
    message: str
    method: str | None = None
    route: str | None = None
    status_code: int | None = None
    latency_ms: float | None = None
    failure_type: str = "none"
    operation: str | None = None
    metadata: dict[str, str | int | float | bool | None] = {}


class RequestTelemetrySummary(BaseModel):
    request_id: str
    session_id: str
    started_at: datetime
    completed_at: datetime
    method: str
    route: str
    status_code: int
    success: bool
    latency_ms: float
    failure_type: str = "none"
    event_count: int
    event_names: list[str]
    scenario: str | None = None
    has_analysis: bool = False
    category: str = "business"


def percentile(values: list[float], percentage: int) -> float:
    """Nearest-rank percentile."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, -(-percentage * len(ordered) // 100))
    return ordered[rank - 1]


class SessionTelemetryStore:
    def __init__(self, max_events: int = 1000, max_requests: int = 500) -> None:
        self.max_events, self.max_requests = max_events, max_requests
        self._lock = RLock()
        self.reset()

    def reset(self) -> tuple[str, str]:
        with self._lock:
            previous = getattr(self, "session_id", "")
            self.session_id, self.started_at = uuid4().hex, datetime.now(UTC)
            self.revision = 0
            self.events: deque[TelemetryEvent] = deque(maxlen=self.max_events)
            self.requests: deque[RequestTelemetrySummary] = deque(maxlen=self.max_requests)
            self.record(
                "telemetry_session_started",
                "-",
                "Session telemetry started",
                increment_revision=False,
            )
            return previous, self.session_id

    def record(
        self,
        event_name: str,
        request_id: str,
        message: str,
        increment_revision: bool = True,
        **fields: object,
    ) -> None:
        allowed = {k: v for k, v in fields.items() if k in TelemetryEvent.model_fields}
        with self._lock:
            self.events.append(
                TelemetryEvent(
                    session_id=self.session_id,
                    event_name=event_name,
                    request_id=request_id,
                    message=message[:300],
                    **allowed,
                )
            )
            if increment_revision:
                self.revision += 1

    def finish(
        self,
        request_id: str,
        started_at: datetime,
        method: str,
        route: str,
        status_code: int,
        latency_ms: float,
        failure_type: str = "none",
        category: str = "business",
    ) -> None:
        with self._lock:
            names = [e.event_name for e in self.events if e.request_id == request_id]
            self.requests.append(
                RequestTelemetrySummary(
                    request_id=request_id,
                    session_id=self.session_id,
                    started_at=started_at,
                    completed_at=datetime.now(UTC),
                    method=method,
                    route=route,
                    status_code=status_code,
                    success=status_code < 400,
                    latency_ms=latency_ms,
                    failure_type=failure_type,
                    event_count=len(names),
                    event_names=names,
                    category=category,
                )
            )
            if category == "business":
                self.revision += 1

    def list_requests(
        self,
        limit: int = 100,
        include_health: bool = False,
        include_static: bool = False,
        status: int | None = None,
        route: str | None = None,
        failure_type: str | None = None,
        success: bool | None = None,
        include_internal: bool = False,
    ) -> list[RequestTelemetrySummary]:
        rows = list(reversed(self.requests))
        return [
            r
            for r in rows
            if (
                include_internal
                or r.category == "business"
                or (include_health and r.category == "health")
                or (include_static and r.category == "static")
            )
            and (include_health or r.category != "health")
            and (include_static or not r.route.startswith(("/static/", "/favicon.ico")))
            and (status is None or r.status_code == status)
            and (route is None or r.route == route)
            and (failure_type is None or r.failure_type == failure_type)
            and (success is None or r.success is success)
        ][:limit]

    def detail(
        self, request_id: str
    ) -> tuple[RequestTelemetrySummary | None, list[TelemetryEvent]]:
        summary = next((r for r in self.requests if r.request_id == request_id), None)
        return summary, [e for e in self.events if e.request_id == request_id]

    def summary(self) -> dict[str, object]:
        rows = [row for row in self.requests if row.category == "business"]
        lat = [r.latency_ms for r in rows]
        server_rows = [r for r in rows if r.status_code >= 500]
        failures = Counter(r.failure_type for r in server_rows)
        routes = Counter(r.route for r in rows)
        statuses = Counter(str(r.status_code) for r in rows)
        failed = sum(not r.success for r in rows)
        server_failed = len(server_rows)
        slow_successes = sum(r.success and r.failure_type == "slow_request" for r in rows)
        slow = max(rows, key=lambda r: r.latency_ms, default=None)
        return {
            "session_id": self.session_id,
            "started_at": self.started_at,
            "generated_at": datetime.now(UTC),
            "uptime_seconds": (datetime.now(UTC) - self.started_at).total_seconds(),
            "total_requests": len(rows),
            "total_business_requests": len(rows),
            "successful_requests": len(rows) - failed,
            "failed_requests": failed,
            "client_error_requests": sum(400 <= r.status_code < 500 for r in rows),
            "server_error_requests": sum(r.status_code >= 500 for r in rows),
            "server_error_rate_percentage": round(server_failed / max(len(rows), 1) * 100, 2),
            "slow_successful_requests": slow_successes,
            "error_rate_percentage": round(failed / max(len(rows), 1) * 100, 2),
            "average_latency_ms": round(sum(lat) / max(len(lat), 1), 2),
            "p50_latency_ms": percentile(lat, 50),
            "p95_latency_ms": percentile(lat, 95),
            "p99_latency_ms": percentile(lat, 99),
            "slowest_route": slow.route if slow else None,
            "slowest_request_id": slow.request_id if slow else None,
            "dominant_failure_type": failures.most_common(1)[0][0] if failures else "none",
            "dominant_server_failure": failures.most_common(1)[0][0] if failures else "none",
            "status_code_distribution": dict(statuses),
            "route_distribution": dict(routes),
            "failure_distribution": dict(failures),
            "scenario_distribution": dict(failures),
        }
