import contextvars
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.config import Settings

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    """Small JSON formatter that only emits approved contextual fields."""

    fields = (
        "event_name",
        "method",
        "route",
        "status_code",
        "latency_ms",
        "failure_type",
        "provider",
        "model",
        "operation",
        "fallback_reason",
        "exception_type",
        "http_status",
        "input_size_chars",
        "schema_name",
    )

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.settings.otel_service_name,
            "environment": self.settings.app_env,
            "version": self.settings.app_version,
            "request_id": request_id_var.get(),
        }
        data.update(
            {field: getattr(record, field) for field in self.fields if hasattr(record, field)}
        )
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def configure_logging(settings: Settings) -> logging.Logger:
    logger = logging.getLogger("reliability_copilot")
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(settings))
    logger.addHandler(handler)
    logger.setLevel(settings.log_level.upper())
    logger.propagate = False
    return logger
