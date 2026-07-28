import logging
import re
import time
import uuid
from datetime import UTC, datetime

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.logging_config import request_id_var
from app.telemetry import set_span_attributes
from app.telemetry_store import SessionTelemetryStore

SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def request_category(path: str) -> str:
    if path.startswith("/health/"):
        return "health"
    if path.startswith(("/static/", "/favicon.ico")):
        return "static"
    if path.startswith("/api/telemetry/"):
        return "observability_control"
    if path == "/api/ai/status":
        return "ai_control"
    if path == "/":
        return "dashboard"
    return "business"


class CorrelationMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, logger: logging.Logger, store: SessionTelemetryStore) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.logger = logger
        self.store = store

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        supplied = request.headers.get("X-Request-ID", "")
        request_id = supplied if SAFE_REQUEST_ID.fullmatch(supplied) else str(uuid.uuid4())
        token = request_id_var.set(request_id)
        request.state.request_id = request_id
        start = time.perf_counter()
        started_at = datetime.now(UTC)
        category = request_category(request.url.path)
        tracked = category != "static"
        if tracked:
            self.store.record(
                "request_started",
                request_id,
                "Request started",
                method=request.method,
                route=request.url.path,
                metadata={"category": category},
                increment_revision=category == "business",
            )
        set_span_attributes(
            **{
                "http.request_id": request_id,
                "app.operation": f"{request.method} {request.url.path}",
            }
        )
        try:
            response = await call_next(request)
        finally:
            latency = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        if tracked:
            failure = getattr(request.state, "failure_type", "none")
            if failure == "none":
                _, correlated = self.store.detail(request_id)
                failure = next(
                    (
                        event.failure_type
                        for event in reversed(correlated)
                        if event.failure_type != "none"
                    ),
                    "none",
                )
            self.store.record(
                "request_completed",
                request_id,
                "Request completed",
                method=request.method,
                route=request.url.path,
                status_code=response.status_code,
                latency_ms=latency,
                failure_type=failure,
                metadata={"category": category},
                increment_revision=category == "business",
            )
            self.store.finish(
                request_id,
                started_at,
                request.method,
                request.url.path,
                response.status_code,
                latency,
                failure,
                category,
            )
        self.logger.info(
            "Request completed",
            extra={
                "event_name": "request_completed",
                "method": request.method,
                "route": request.url.path,
                "status_code": response.status_code,
                "latency_ms": latency,
            },
        )
        request_id_var.reset(token)
        return response
