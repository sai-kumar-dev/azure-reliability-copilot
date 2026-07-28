import asyncio
import json
from typing import Protocol

from pydantic import BaseModel

from app.config import Settings


class AnalysisContent(BaseModel):
    overview: str
    probable_cause: str
    evidence: list[str]
    recommended_actions: list[str]
    confidence: str
    limitations: list[str]


class ProviderFailure(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason


class AnalysisProvider(Protocol):
    name: str
    model: str

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent: ...


class LocalAnalysisProvider:
    name, model = "local", "deterministic-v1"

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


class GeminiAnalysisProvider:
    name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self.settings, self.model = settings, settings.gemini_model

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        if not self.settings.gemini_api_key:
            raise ProviderFailure("provider_not_configured")
        try:
            from google import genai  # type: ignore[import-not-found]

            client = genai.Client(api_key=self.settings.gemini_api_key)
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=self.model,
                contents=json.dumps(payload)[: self.settings.ai_max_input_chars],
                config={
                    "temperature": self.settings.gemini_temperature,
                    "max_output_tokens": self.settings.ai_max_output_tokens,
                    "response_mime_type": "application/json",
                    "response_json_schema": AnalysisContent.model_json_schema(),
                },
            )
            return AnalysisContent.model_validate_json(response.text)
        except ProviderFailure:
            raise
        except TimeoutError as exc:
            raise ProviderFailure("provider_timeout") from exc
        except Exception as exc:
            raise ProviderFailure("provider_invalid_output") from exc


class GroqAnalysisProvider:
    name = "groq"

    def __init__(self, settings: Settings) -> None:
        self.settings, self.model = settings, settings.groq_model

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        if not self.settings.groq_api_key:
            raise ProviderFailure("provider_not_configured")
        try:
            from groq import Groq  # type: ignore[import-not-found]

            client = Groq(
                api_key=self.settings.groq_api_key, timeout=self.settings.groq_timeout_seconds
            )
            schema = AnalysisContent.model_json_schema()
            schema["additionalProperties"] = False
            response = await asyncio.to_thread(
                client.chat.completions.create,
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "Analyze only supplied telemetry; return schema JSON.",
                    },
                    {
                        "role": "user",
                        "content": json.dumps(payload)[: self.settings.ai_max_input_chars],
                    },
                ],
                temperature=self.settings.groq_temperature,
                max_tokens=self.settings.ai_max_output_tokens,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "analysis", "strict": True, "schema": schema},
                },
            )
            return AnalysisContent.model_validate_json(response.choices[0].message.content)
        except ProviderFailure:
            raise
        except TimeoutError as exc:
            raise ProviderFailure("provider_timeout") from exc
        except Exception as exc:
            raise ProviderFailure("provider_invalid_output") from exc
