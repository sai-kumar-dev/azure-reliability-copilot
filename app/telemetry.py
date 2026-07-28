import logging
from typing import Any

from opentelemetry import trace

from app.config import Settings

_configured = False


def configure_telemetry(settings: Settings, logger: logging.Logger) -> str:
    global _configured
    if not settings.enable_azure_monitor:
        logger.info("Azure Monitor disabled", extra={"event_name": "azure_monitor_disabled"})
        return "disabled"
    if not settings.applicationinsights_connection_string:
        logger.info(
            "Azure Monitor unavailable: no connection string",
            extra={"event_name": "azure_monitor_disabled"},
        )
        return "unavailable"
    if _configured:
        return "configured"
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(
            connection_string=settings.applicationinsights_connection_string,
            resource_attributes={
                "service.name": settings.otel_service_name,
                "service.version": settings.app_version,
                "deployment.environment": settings.app_env,
            },
            logger_name="reliability_copilot",
        )
        _configured = True
        logger.info("Azure Monitor configured", extra={"event_name": "azure_monitor_configured"})
        return "configured"
    except Exception as exc:
        logger.warning(
            "Azure Monitor initialization failed (%s); continuing without export",
            type(exc).__name__,
            extra={"event_name": "azure_monitor_disabled"},
        )
        return "unavailable"


def set_span_attributes(**attributes: Any) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        for name, value in attributes.items():
            if value is not None:
                span.set_attribute(name, value)


def record_exception(exc: Exception) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        span.record_exception(exc)
