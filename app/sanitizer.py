import re
from typing import Any

SENSITIVE = re.compile(
    r"password|passwd|secret|token|api_?key|authorization|cookie|connection_string|"
    r"instrumentation_key|client_secret|private_key|tenant_id|subscription_id",
    re.I,
)
VALUE_SECRET = re.compile(r"(InstrumentationKey=|Bearer\s+|sk-[A-Za-z0-9]{12,})", re.I)


def sanitize(value: Any, depth: int = 0) -> Any:
    if depth >= 4:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {
            str(key)[:80]: (
                "[REDACTED]" if SENSITIVE.search(str(key)) else sanitize(item, depth + 1)
            )
            for key, item in list(value.items())[:50]
        }
    if isinstance(value, list | tuple):
        return [sanitize(item, depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return "[REDACTED]" if VALUE_SECRET.search(value) else value[:1000]
    if value is None or isinstance(value, bool | int | float):
        return value
    return str(value)[:200]
