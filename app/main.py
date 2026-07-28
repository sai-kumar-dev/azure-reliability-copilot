import csv
import io
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.dependencies import get_order_service, get_summarizer
from app.exceptions import ServiceError
from app.logging_config import configure_logging
from app.middleware import CorrelationMiddleware
from app.models import IncidentPayload, IncidentSummary, OrderRequest, OrderResult, ProblemDetail
from app.sanitizer import sanitize
from app.services.ai_orchestrator import AnalysisOrchestrator
from app.services.incident_summarizer import IncidentSummarizer, build_summarizer
from app.services.order_service import OrderService
from app.telemetry import configure_telemetry, record_exception, set_span_attributes
from app.telemetry_store import SessionTelemetryStore

STATIC = Path(__file__).parent / "static"


class AnalysisSelection(BaseModel):
    provider: Literal["auto", "local", "gemini", "groq", "azure_openai", "configured"] = "auto"
    force_refresh: bool = False


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logger = configure_logging(settings)
    monitor_status = configure_telemetry(settings, logger)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("Application started", extra={"event_name": "application_started"})
        yield

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.monitor_status = monitor_status
    app.state.telemetry_store = SessionTelemetryStore(
        settings.session_max_events, settings.session_max_requests
    )
    app.state.order_service = OrderService(settings, logger, app.state.telemetry_store)
    app.state.summarizer = build_summarizer(settings, logger)
    app.state.analysis_orchestrator = AnalysisOrchestrator(
        settings, app.state.telemetry_store, logger
    )
    app.add_middleware(CorrelationMiddleware, logger=logger, store=app.state.telemetry_store)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-Request-ID"],
        )
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def problem(request: Request, exc: ServiceError) -> JSONResponse:
        failure_type = {
            "controlled-validation": "validation_error",
            "payment-timeout": "payment_timeout",
            "inventory-failure": "inventory_failure",
        }.get(exc.problem_type, "unexpected_error")
        logger.warning(
            "Order processing failed",
            extra={"event_name": "order_processing_failed", "failure_type": failure_type},
        )
        app.state.telemetry_store.record(
            "order_processing_failed",
            request.state.request_id,
            "Order processing failed",
            failure_type=failure_type,
        )
        record_exception(exc)
        set_span_attributes(**{"app.failure_type": exc.problem_type})
        body = ProblemDetail(
            type=f"https://example.local/problems/{exc.problem_type}",
            title=exc.title,
            status=exc.status_code,
            detail=exc.detail,
            instance=request.url.path,
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError) -> JSONResponse:
        return problem(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        del exc
        body = ProblemDetail(
            type="https://example.local/problems/validation-error",
            title="Request validation failed",
            status=422,
            detail="The request did not satisfy the API contract.",
            instance=request.url.path,
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unexpected request failure", extra={"event_name": "request_failed"})
        record_exception(exc)
        body = ProblemDetail(
            type="https://example.local/problems/internal-error",
            title="Internal server error",
            status=500,
            detail="An unexpected error occurred.",
            instance=request.url.path,
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    @app.get("/", include_in_schema=False)
    async def dashboard() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/favicon.ico", include_in_schema=False, status_code=204)
    async def favicon() -> None:
        return None

    @app.get("/api/telemetry/session")
    async def telemetry_session(
        limit: int = 100,
        status: int | None = None,
        route: str | None = None,
        failure_type: str | None = None,
        success: bool | None = None,
        include_health: bool = False,
        include_static: bool = False,
        include_internal: bool = False,
    ) -> dict[str, object]:
        rows = app.state.telemetry_store.list_requests(
            min(max(limit, 1), 500),
            include_health,
            include_static,
            status,
            route,
            failure_type,
            success,
            include_internal,
        )
        return {
            "session_id": app.state.telemetry_store.session_id,
            "business_revision": app.state.telemetry_store.revision,
            "requests": [r.model_dump(mode="json") for r in rows],
            "total_matching_count": len(rows),
            "applied_filters": {
                "status": status,
                "route": route,
                "failure_type": failure_type,
                "success": success,
                "include_health": include_health,
                "include_static": include_static,
                "include_internal": include_internal,
            },
        }

    @app.get("/api/telemetry/session/summary")
    async def telemetry_summary() -> dict[str, object]:
        return dict(app.state.telemetry_store.summary())

    @app.get("/api/telemetry/requests/{request_id}")
    async def telemetry_detail(request_id: str, request: Request) -> JSONResponse:
        item, events = app.state.telemetry_store.detail(request_id)
        if not item:
            body = ProblemDetail(
                type="https://example.local/problems/not-found",
                title="Telemetry request not found",
                status=404,
                detail="The request is not present in this process-local session.",
                instance=request.url.path,
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=404, content=body.model_dump())
        first = events[0].timestamp if events else item.started_at
        return JSONResponse(
            {
                "request": item.model_dump(mode="json"),
                "events": [
                    {
                        **e.model_dump(mode="json"),
                        "relative_ms": round((e.timestamp - first).total_seconds() * 1000, 2),
                    }
                    for e in events
                ],
                "interpretation": f"{item.method} {item.route} returned {item.status_code}.",
                "available_analysis_providers": ["local", "gemini", "groq", "azure_openai"],
            }
        )

    @app.post("/api/telemetry/session/reset")
    async def telemetry_reset() -> dict[str, object]:
        previous, new = app.state.telemetry_store.reset()
        app.state.analysis_orchestrator.clear_cache()
        return {
            "previous_session_id": previous,
            "new_session_id": new,
            "started_at": app.state.telemetry_store.started_at,
            "message": "Local telemetry reset; Azure telemetry was not deleted.",
        }

    @app.get("/api/ai/status")
    async def ai_status() -> dict[str, object]:
        return {
            "enabled": settings.enable_ai_analysis,
            "default_chain": ["gemini", "groq", "local"],
            "gemini_configured": bool(settings.gemini_api_key),
            "groq_configured": bool(settings.groq_api_key),
            "gemini_cooldown_active": app.state.analysis_orchestrator.cooldown_active("gemini"),
            "groq_cooldown_active": app.state.analysis_orchestrator.cooldown_active("groq"),
            "azure_openai_configured": bool(
                settings.enable_azure_openai and settings.azure_openai_api_key
            ),
            "cloud_providers_allowed": settings.ai_allow_cloud_providers,
            "local_available": True,
            "cloud_calls_are_user_triggered": True,
        }

    @app.post("/api/telemetry/session/analyze")
    async def analyze_session(body: AnalysisSelection) -> dict[str, object]:
        summary = app.state.telemetry_store.summary()
        result: dict[str, object] = await app.state.analysis_orchestrator.analyze(
            sanitize(summary),
            body.provider,
            f"{app.state.telemetry_store.session_id}:session:{body.provider}:"
            f"{app.state.telemetry_store.revision}",
            body.force_refresh,
            "session_analysis",
            app.state.telemetry_store.session_id,
        )
        return result

    @app.post("/api/telemetry/requests/{request_id}/analyze")
    async def analyze_request(
        request_id: str, body: AnalysisSelection, request: Request
    ) -> JSONResponse:
        item, events = app.state.telemetry_store.detail(request_id)
        if item is None:
            missing = ProblemDetail(
                type="https://example.local/problems/not-found",
                title="Telemetry request not found",
                status=404,
                detail="The request is not present in this local session.",
                instance=request.url.path,
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=404, content=missing.model_dump())
        if item.category != "business":
            ineligible = ProblemDetail(
                type="https://example.local/problems/analysis-ineligible",
                title="Request is not eligible for AI analysis",
                status=422,
                detail="Internal control requests are excluded from AI analysis.",
                instance=request.url.path,
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=422, content=ineligible.model_dump())
        payload = item.model_dump(mode="json")
        payload["event_names"] = [event.event_name for event in events]
        result = await app.state.analysis_orchestrator.analyze(
            sanitize(payload),
            body.provider,
            f"{item.session_id}:{request_id}:{body.provider}:{app.state.telemetry_store.revision}",
            body.force_refresh,
            "request_analysis",
            request_id,
        )
        return JSONResponse(result)

    @app.get("/api/telemetry/requests/{request_id}/export")
    async def request_export(request_id: str, request: Request) -> Response:
        item, events = app.state.telemetry_store.detail(request_id)
        if item is None:
            missing = ProblemDetail(
                type="https://example.local/problems/not-found",
                title="Telemetry request not found",
                status=404,
                detail="The request is not present in this local session.",
                instance=request.url.path,
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=404, content=missing.model_dump())
        first = events[0].timestamp if events else item.started_at
        payload = sanitize(
            {
                "exported_at": datetime.now(UTC),
                "session_id": item.session_id,
                "request": item.model_dump(mode="json"),
                "events": [
                    {
                        **event.model_dump(mode="json"),
                        "relative_ms": round((event.timestamp - first).total_seconds() * 1000, 2),
                    }
                    for event in events
                ],
                "interpretation": f"{item.method} {item.route} returned {item.status_code}.",
            }
        )
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        filename = f"reliability-request-{request_id[:8]}-{stamp}.json"
        return Response(
            json.dumps(payload, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/telemetry/export")
    async def telemetry_export(format: str = "json", include_internal: bool = False) -> Response:
        rows = app.state.telemetry_store.list_requests(500, include_internal=include_internal)
        name = f"reliability-session-{app.state.telemetry_store.session_id[:8]}"
        if format == "csv":
            out = io.StringIO()
            writer = csv.DictWriter(
                out, fieldnames=list(rows[0].model_dump()) if rows else ["request_id"]
            )
            writer.writeheader()
            for row in rows:
                writer.writerow(row.model_dump(mode="json"))
            return Response(
                out.getvalue(),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
            )
        payload = {
            "summary": app.state.telemetry_store.summary(),
            "requests": [r.model_dump(mode="json") for r in rows],
        }
        return Response(
            json.dumps(payload, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{name}.json"'},
        )

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {
            "status": "alive",
            "service": settings.otel_service_name,
            "version": settings.app_version,
        }

    @app.get("/health/ready")
    async def ready() -> dict[str, object]:
        ai = settings.ai_provider if settings.enable_ai_summarizer else "disabled"
        return {
            "status": "ready",
            "checks": {
                "application": "ok",
                "azure_monitor": app.state.monitor_status,
                "ai_summarizer": ai,
            },
        }

    @app.get("/api/info")
    async def info() -> dict[str, object]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
            "azure_monitor_enabled": settings.enable_azure_monitor,
            "azure_monitor_configured": app.state.monitor_status == "configured",
            "ai_summarizer_enabled": settings.enable_ai_summarizer,
            "ai_provider": settings.ai_provider,
            "supported_failure_simulations": [
                "none",
                "payment_timeout",
                "inventory_failure",
                "slow_request",
                "validation_error",
            ],
        }

    @app.post("/api/orders", response_model=OrderResult, status_code=status.HTTP_201_CREATED)
    async def create_order(
        order: OrderRequest,
        request: Request,
        service: Annotated[OrderService, Depends(get_order_service)],
    ) -> OrderResult:
        return await service.process(order, request.state.request_id)

    @app.get("/api/incidents/sample", response_model=IncidentPayload)
    async def sample_incident() -> IncidentPayload:
        end = datetime.now(UTC).replace(second=0, microsecond=0)
        return IncidentPayload(
            period_start=end - timedelta(minutes=10),
            period_end=end,
            service="order-api",
            total_requests=40,
            failed_requests=8,
            p95_latency_ms=1850,
            dominant_failure="payment_timeout",
            affected_operation="POST /api/orders",
            evidence=[
                "8 failed requests returned HTTP 504.",
                "The failed requests shared the payment_timeout failure type.",
                "P95 latency increased to 1850 ms.",
            ],
            cause_confirmed=False,
        )

    @app.post("/api/incidents/summarize", response_model=IncidentSummary)
    async def summarize(
        incident: IncidentPayload,
        summarizer: Annotated[IncidentSummarizer, Depends(get_summarizer)],
    ) -> IncidentSummary:
        result = await summarizer.summarize(incident)
        logger.info(
            "Incident summary generated",
            extra={"event_name": "incident_summary_generated"},
        )
        return result

    return app


app = create_app()
