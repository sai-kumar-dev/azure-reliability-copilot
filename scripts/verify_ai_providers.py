"""Direct, opt-in cloud provider verification with safe output."""

import argparse
import asyncio
import inspect
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.services.ai_providers import (
    GeminiAnalysisProvider,
    GroqAnalysisProvider,
    ProviderFailure,
    ProviderProbe,
    RequestAnalysisContent,
    SessionAnalysisContent,
    classify_failure,
)
from app.services.schema_adapters import (
    build_gemini_json_schema,
    build_groq_strict_schema,
    schema_summary,
)

MODES = ("text", "json", "probe", "request", "session")
MODELS: dict[str, type[BaseModel]] = {
    "probe": ProviderProbe,
    "request": RequestAnalysisContent,
    "session": SessionAnalysisContent,
}


def payload_for(mode: str, provider: str) -> dict[str, object]:
    if mode == "probe":
        return {
            "instruction": "Return status ok, the selected provider name, and a brief summary.",
            "provider": provider,
        }
    if mode == "request":
        return {
            "method": "POST",
            "route": "/api/orders",
            "status_code": 201,
            "latency_ms": 12.0,
            "failure_type": "none",
        }
    return {
        "total_business_requests": 2,
        "successful_requests": 2,
        "client_error_requests": 0,
        "server_error_requests": 0,
        "server_error_rate_percentage": 0.0,
        "p95_latency_ms": 12.0,
        "dominant_server_failure": "none",
        "route_distribution": {"POST /api/orders": 2},
    }


async def basic_gemini(settings: Settings, mode: str) -> None:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    config = types.GenerateContentConfig(
        temperature=0,
        max_output_tokens=100,
        response_mime_type="application/json" if mode == "json" else None,
    )
    response = await asyncio.wait_for(
        asyncio.to_thread(
            client.models.generate_content,
            model=settings.gemini_model,
            contents=(
                'Return {"status":"ok"} and nothing else.'
                if mode == "json"
                else "Reply with the single word ok."
            ),
            config=config,
        ),
        timeout=settings.gemini_timeout_seconds,
    )
    text = getattr(response, "text", None)
    if not text:
        raise ValueError("empty provider output")
    if mode == "json":
        json.loads(text)


async def basic_groq(settings: Settings, mode: str) -> None:
    from groq import Groq

    client = Groq(api_key=settings.groq_api_key, timeout=settings.groq_timeout_seconds)
    create: Any = client.chat.completions.create
    arguments: dict[str, Any] = {
        "model": settings.groq_model,
        "messages": [
            {
                "role": "user",
                "content": (
                    'Return {"status":"ok"} and nothing else.'
                    if mode == "json"
                    else "Reply with the single word ok."
                ),
            }
        ],
        "temperature": 0,
        "max_tokens": 100,
    }
    if mode == "json":
        arguments["response_format"] = {"type": "json_object"}
    if "reasoning_effort" in inspect.signature(create).parameters:
        arguments["reasoning_effort"] = settings.groq_reasoning_effort
    response = await asyncio.to_thread(create, **arguments)
    text = response.choices[0].message.content
    if not text:
        raise ValueError("empty provider output")
    if mode == "json":
        json.loads(text)


def summary_for(provider: str, mode: str) -> dict[str, Any] | None:
    model = MODELS.get(mode)
    if model is None:
        return None
    name = model.__name__[:48]
    schema = (
        build_gemini_json_schema(model) if provider == "gemini" else build_groq_strict_schema(model)
    )
    return schema_summary(schema, name)


async def verify(provider: str, mode: str, settings: Settings, show_schema_summary: bool) -> bool:
    configured = bool(settings.gemini_api_key if provider == "gemini" else settings.groq_api_key)
    model_name = settings.gemini_model if provider == "gemini" else settings.groq_model
    summary = summary_for(provider, mode)
    started = perf_counter()
    success = False
    reason: str | None = None
    exception_type: str | None = None
    http_status: int | None = None
    try:
        if not configured:
            raise ProviderFailure("provider_not_configured")
        if mode in ("text", "json"):
            operation = basic_gemini if provider == "gemini" else basic_groq
            await operation(settings, mode)
        else:
            implementation = (
                GeminiAnalysisProvider(settings)
                if provider == "gemini"
                else GroqAnalysisProvider(settings)
            )
            await implementation.generate_structured(payload_for(mode, provider), MODELS[mode])
        success = True
    except ProviderFailure as exc:
        reason, exception_type, http_status = (
            exc.reason,
            exc.exception_type,
            exc.http_status,
        )
    except Exception as exc:
        reason = classify_failure(exc)
        exception_type = type(exc).__name__
        http_status = getattr(exc, "status_code", None)
    latency_ms = round((perf_counter() - started) * 1000, 2)
    print(
        f"provider={provider} mode={mode} configured={configured} "
        f"http_success={success} generated_by={provider if success else 'none'} "
        f"model={model_name} failure_reason={reason} "
        f"exception_type={exception_type} http_status={http_status} "
        f"schema_name={summary['schema_name'] if summary else None} "
        f"schema_properties={summary['property_count'] if summary else 0} "
        f"schema_objects={summary['object_count'] if summary else 0} "
        f"latency_ms={latency_ms} fallback_used=False"
    )
    if show_schema_summary and summary:
        print("schema_summary=" + json.dumps(summary, sort_keys=True))
    return success


async def run(
    selected: str, mode: str, show_schema_summary: bool, settings: Settings | None = None
) -> int:
    active_settings = settings or Settings(
        ai_max_input_chars=min(Settings().ai_max_input_chars, 2000),
        ai_max_output_tokens=Settings().ai_max_output_tokens,
    )
    providers = ["gemini", "groq"] if selected == "all" else [selected]
    results = [
        await verify(provider, mode, active_settings, show_schema_summary) for provider in providers
    ]
    return 0 if all(results) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["gemini", "groq", "all"], required=True)
    parser.add_argument("--mode", choices=MODES, default="probe")
    parser.add_argument("--show-schema-summary", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run(args.provider, args.mode, args.show_schema_summary))


if __name__ == "__main__":
    raise SystemExit(main())
