import asyncio
import inspect
import json
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel

from app.config import Settings
from app.services.schema_adapters import (
    build_gemini_json_schema,
    build_groq_strict_schema,
)

OutputModel = TypeVar("OutputModel", bound=BaseModel)


class AnalysisContent(BaseModel):
    overview: str
    probable_cause: str
    evidence: list[str]
    recommended_actions: list[str]
    confidence: str
    limitations: list[str]


class RequestAnalysisContent(BaseModel):
    overview: str
    outcome: str
    probable_cause: str
    evidence: list[str]
    latency_assessment: str
    recommended_actions: list[str]
    confidence: str
    limitations: list[str]


class SessionAnalysisContent(BaseModel):
    health_assessment: str
    executive_summary: str
    key_findings: list[str]
    dominant_failure_pattern: str
    latency_findings: str
    affected_routes: list[str]
    evidence: list[str]
    prioritized_actions: list[str]
    confidence: str
    limitations: list[str]


class ProviderProbe(BaseModel):
    status: Literal["ok"]
    provider: str
    summary: str


class ProviderFailure(Exception):
    def __init__(
        self, reason: str, exception_type: str | None = None, http_status: int | None = None
    ) -> None:
        self.reason = reason
        self.exception_type = exception_type
        self.http_status = http_status


def classify_failure(exc: Exception) -> str:
    text = f"{type(exc).__name__} {exc}".lower()
    if isinstance(exc, TimeoutError) or "timeout" in text:
        return "provider_timeout"
    if "rate" in text and ("limit" in text or "429" in text):
        return "provider_rate_limited"
    if any(term in text for term in ("authentication", "unauthorized", "401", "forbidden")):
        return "provider_authentication_failed"
    if any(term in text for term in ("refusal", "safety", "blocked")):
        return "provider_refused"
    if any(term in text for term in ("connection", "transport", "network")):
        return "provider_transport_error"
    if any(term in text for term in ("validation", "json", "schema", "empty")) or (
        "400" in text and "structured" in text
    ):
        return "provider_invalid_output"
    return "provider_internal_error"


class AnalysisProvider(Protocol):
    name: str
    model: str
    cloud: bool

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent: ...
    async def analyze_request(self, payload: dict[str, object]) -> RequestAnalysisContent: ...
    async def analyze_session(self, payload: dict[str, object]) -> SessionAnalysisContent: ...


class LocalAnalysisProvider:
    name, model = "local", "deterministic-v1"
    cloud = False

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        failure = str(payload.get("failure_type", "none"))
        status = payload.get("status_code", "unknown")
        cause = {
            "payment_timeout": "The simulated payment timeout is the probable cause.",
            "inventory_failure": "The simulated inventory failure is the probable cause.",
            "validation_error": "The request was rejected by controlled validation.",
            "slow_request": "The configured slow-request simulation explains the observed latency.",
            "unexpected_error": (
                "An unexpected server error was observed; its cause is unconfirmed."
            ),
        }.get(failure, "No failure was observed in the supplied telemetry.")
        return AnalysisContent(
            overview=f"Observed status {status} with failure type {failure}.",
            probable_cause=cause,
            evidence=[f"status_code={status}", f"failure_type={failure}"],
            recommended_actions=[
                "Correlate the request ID with traces and logs.",
                "Validate conclusions before changing production settings.",
            ],
            confidence="high" if failure != "unexpected_error" else "low",
            limitations=["Process-local telemetry only.", "Human validation is required."],
        )

    async def analyze_request(self, payload: dict[str, object]) -> RequestAnalysisContent:
        base = await self.analyze(payload)
        status = int(str(payload.get("status_code", 0)))
        latency = float(str(payload.get("latency_ms", 0)))
        return RequestAnalysisContent(
            overview=base.overview,
            outcome=f"Request completed with HTTP {status}.",
            probable_cause=base.probable_cause,
            evidence=base.evidence,
            latency_assessment=f"Observed latency was {latency:.2f} ms.",
            recommended_actions=base.recommended_actions,
            confidence=base.confidence,
            limitations=base.limitations,
        )

    async def analyze_session(self, payload: dict[str, object]) -> SessionAnalysisContent:
        total = int(str(payload.get("total_business_requests", payload.get("total_requests", 0))))
        server = int(str(payload.get("server_error_requests", 0)))
        client = int(str(payload.get("client_error_requests", 0)))
        p95 = float(str(payload.get("p95_latency_ms", 0)))
        rate = float(str(payload.get("server_error_rate_percentage", 0)))
        routes = payload.get("route_distribution")
        affected = list(routes.keys())[:5] if isinstance(routes, dict) else []
        health = (
            "insufficient_data"
            if total == 0
            else "unhealthy"
            if server / total >= 0.5
            else ("degraded" if server or p95 >= 1000 else "healthy")
        )
        return SessionAnalysisContent(
            health_assessment=health,
            executive_summary=(
                f"{total} business requests included {server} server failures "
                f"and {client} client rejections."
            ),
            key_findings=[
                f"Server error rate: {rate:.2f}%.",
                f"P95 latency: {p95:.2f} ms.",
            ],
            dominant_failure_pattern=str(payload.get("dominant_server_failure", "none")),
            latency_findings=f"P95 latency was {p95:.2f} ms.",
            affected_routes=affected,
            evidence=[f"total_business_requests={total}", f"server_error_requests={server}"],
            prioritized_actions=[
                "Inspect correlated server failures.",
                "Review slow successful requests.",
            ],
            confidence="low" if total < 5 else "medium",
            limitations=["Process-local business telemetry only.", "Human validation is required."],
        )


def as_request(content: AnalysisContent, payload: dict[str, object]) -> RequestAnalysisContent:
    return RequestAnalysisContent(
        overview=content.overview,
        outcome=f"Request completed with HTTP {payload.get('status_code')}.",
        probable_cause=content.probable_cause,
        evidence=content.evidence,
        latency_assessment=f"Observed latency was {payload.get('latency_ms', 0)} ms.",
        recommended_actions=content.recommended_actions,
        confidence=content.confidence,
        limitations=content.limitations,
    )


def as_session(content: AnalysisContent, payload: dict[str, object]) -> SessionAnalysisContent:
    total = int(str(payload.get("total_business_requests", 0)))
    routes = payload.get("route_distribution")
    affected = list(routes.keys())[:5] if isinstance(routes, dict) else []
    return SessionAnalysisContent(
        health_assessment="insufficient_data" if total == 0 else "degraded",
        executive_summary=content.overview,
        key_findings=content.evidence,
        dominant_failure_pattern=content.probable_cause,
        latency_findings=f"P95 latency was {payload.get('p95_latency_ms', 0)} ms.",
        affected_routes=affected,
        evidence=content.evidence,
        prioritized_actions=content.recommended_actions,
        confidence=content.confidence,
        limitations=content.limitations,
    )


class GeminiAnalysisProvider:
    name = "gemini"
    cloud = True

    def __init__(self, settings: Settings) -> None:
        self.settings, self.model = settings, settings.gemini_model

    async def generate_structured(
        self, payload: dict[str, object], output_model: type[OutputModel]
    ) -> OutputModel:
        if not self.settings.gemini_api_key:
            raise ProviderFailure("provider_not_configured")
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.settings.gemini_api_key)
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=self.model,
                    contents=json.dumps(payload)[: self.settings.ai_max_input_chars],
                    config=types.GenerateContentConfig(
                        system_instruction=(
                            "Analyze only the supplied sanitized telemetry. "
                            "Return only JSON matching the provided schema."
                        ),
                        temperature=self.settings.gemini_temperature,
                        max_output_tokens=self.settings.ai_max_output_tokens,
                        response_mime_type="application/json",
                        response_json_schema=build_gemini_json_schema(output_model),
                    ),
                ),
                timeout=self.settings.gemini_timeout_seconds,
            )
            parsed = getattr(response, "parsed", None)
            if parsed is not None:
                return output_model.model_validate(parsed)
            if not getattr(response, "text", None):
                raise ValueError("empty provider output")
            return output_model.model_validate_json(response.text or "")
        except ProviderFailure:
            raise
        except Exception as exc:
            raise ProviderFailure(
                classify_failure(exc),
                type(exc).__name__,
                getattr(exc, "status_code", None),
            ) from exc

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        return await self.generate_structured(payload, AnalysisContent)

    async def analyze_request(self, payload: dict[str, object]) -> RequestAnalysisContent:
        return await self.generate_structured(payload, RequestAnalysisContent)

    async def analyze_session(self, payload: dict[str, object]) -> SessionAnalysisContent:
        return await self.generate_structured(payload, SessionAnalysisContent)


class GroqAnalysisProvider:
    name = "groq"
    cloud = True

    def __init__(self, settings: Settings) -> None:
        self.settings, self.model = settings, settings.groq_model

    async def generate_structured(
        self, payload: dict[str, object], output_model: type[OutputModel]
    ) -> OutputModel:
        if not self.settings.groq_api_key:
            raise ProviderFailure("provider_not_configured")
        try:
            from groq import Groq

            client = Groq(
                api_key=self.settings.groq_api_key, timeout=self.settings.groq_timeout_seconds
            )
            schema = build_groq_strict_schema(output_model)
            create_completion: Any = client.chat.completions.create
            arguments: dict[str, Any] = {
                "model": self.model,
                "messages": [
                    {
                        "role": "system",
                        "content": "Analyze only supplied telemetry; return schema JSON.",
                    },
                    {
                        "role": "user",
                        "content": json.dumps(payload)[: self.settings.ai_max_input_chars],
                    },
                ],
                "temperature": self.settings.groq_temperature,
                # gpt-oss completion tokens include hidden reasoning tokens. The
                # larger session contract needs enough room to reach its JSON output.
                "max_tokens": max(
                    self.settings.ai_max_output_tokens,
                    2000 if output_model is SessionAnalysisContent else 0,
                ),
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": output_model.__name__[:48],
                        "strict": True,
                        "schema": schema,
                    },
                },
            }
            if "reasoning_effort" in inspect.signature(create_completion).parameters:
                arguments["reasoning_effort"] = self.settings.groq_reasoning_effort
            response = await asyncio.to_thread(create_completion, **arguments)
            return output_model.model_validate_json(response.choices[0].message.content or "")
        except ProviderFailure:
            raise
        except Exception as exc:
            raise ProviderFailure(
                classify_failure(exc),
                type(exc).__name__,
                getattr(exc, "status_code", None),
            ) from exc

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        return await self.generate_structured(payload, AnalysisContent)

    async def analyze_request(self, payload: dict[str, object]) -> RequestAnalysisContent:
        return await self.generate_structured(payload, RequestAnalysisContent)

    async def analyze_session(self, payload: dict[str, object]) -> SessionAnalysisContent:
        return await self.generate_structured(payload, SessionAnalysisContent)


class AzureOpenAIAnalysisProvider:
    name = "azure_openai"
    cloud = True

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.azure_openai_deployment or "unconfigured"

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        if not self.settings.enable_azure_openai or not all(
            (
                self.settings.azure_openai_endpoint,
                self.settings.azure_openai_api_key,
                self.settings.azure_openai_deployment,
                self.settings.azure_openai_api_version,
            )
        ):
            raise ProviderFailure("provider_not_configured")
        try:
            from openai import AsyncAzureOpenAI

            client = AsyncAzureOpenAI(
                azure_endpoint=self.settings.azure_openai_endpoint or "",
                api_key=self.settings.azure_openai_api_key,
                api_version=self.settings.azure_openai_api_version,
                timeout=12,
                max_retries=0,
            )
            response = await client.chat.completions.create(
                model=self.model,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Analyze only supplied telemetry. Return required JSON; "
                            "do not invent facts."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(payload)[: self.settings.ai_max_input_chars],
                    },
                ],
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("empty provider output")
            return AnalysisContent.model_validate_json(content)
        except ProviderFailure:
            raise
        except Exception as exc:
            raise ProviderFailure(
                classify_failure(exc),
                type(exc).__name__,
                getattr(exc, "status_code", None),
            ) from exc

    async def analyze_request(self, payload: dict[str, object]) -> RequestAnalysisContent:
        return as_request(await self.analyze(payload), payload)

    async def analyze_session(self, payload: dict[str, object]) -> SessionAnalysisContent:
        return as_session(await self.analyze(payload), payload)
