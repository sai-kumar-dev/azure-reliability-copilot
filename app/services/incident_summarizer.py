import json
import logging
from typing import Protocol

from app.config import Settings
from app.models import IncidentPayload, IncidentSummary

LIMITATIONS = [
    "The summary is based only on supplied aggregate telemetry.",
    "A human engineer should validate the probable cause.",
]


class IncidentSummarizer(Protocol):
    async def summarize(self, incident: IncidentPayload) -> IncidentSummary: ...


class LocalIncidentSummarizer:
    async def summarize(self, incident: IncidentPayload) -> IncidentSummary:
        rate = (
            incident.failed_requests / incident.total_requests * 100
            if incident.total_requests
            else 0
        )
        qualifier = "confirmed cause" if incident.cause_confirmed else "probable cause"
        cause = incident.dominant_failure.replace("_", " ")
        actions = {
            "payment_timeout": [
                "Inspect payment dependency latency and health.",
                "Review client and server timeout thresholds.",
                "Evaluate bounded retries with backoff after validating dependency health.",
            ],
            "inventory_failure": [
                "Check inventory service availability and dependency exceptions.",
                "Verify graceful degradation behaviour.",
                "Validate retry and circuit-breaker behaviour.",
            ],
            "slow_request": [
                "Inspect request and dependency duration.",
                "Review P95 and P99 latency by operation.",
                "Profile slow operations and confirm dependency contribution.",
            ],
        }.get(
            incident.dominant_failure,
            [
                "Correlate failed requests with exceptions and traces.",
                "Compare endpoint latency and failure rates.",
                "Validate findings before changing production settings.",
            ],
        )
        confidence = (
            "high"
            if incident.cause_confirmed and len(incident.evidence) >= 2
            else "medium"
            if incident.dominant_failure != "unknown" and len(incident.evidence) >= 2
            else "low"
        )
        return IncidentSummary(
            summary=(
                f"{incident.failed_requests} of {incident.total_requests} requests failed "
                f"({rate:.1f}%) for {incident.affected_operation}; P95 latency was "
                f"{incident.p95_latency_ms:.0f} ms."
            ),
            probable_cause=f"The {qualifier} is {cause}, based on the supplied evidence.",
            recommended_actions=actions,
            confidence=confidence,
            generated_by="local",
            limitations=LIMITATIONS,
        )


class AzureOpenAIIncidentSummarizer:
    def __init__(
        self, settings: Settings, fallback: LocalIncidentSummarizer, logger: logging.Logger
    ) -> None:
        self.settings, self.fallback, self.logger = settings, fallback, logger

    async def summarize(self, incident: IncidentPayload) -> IncidentSummary:
        try:
            from openai import AsyncAzureOpenAI

            client = AsyncAzureOpenAI(
                azure_endpoint=self.settings.azure_openai_endpoint or "",
                api_key=self.settings.azure_openai_api_key,
                api_version=self.settings.azure_openai_api_version or "",
                timeout=15,
                max_retries=0,
            )
            prompt = (
                "Use only supplied telemetry. Do not invent events, users, services, or metrics. "
                "State uncertainty. Say probable cause unless cause_confirmed is true. Provide at "
                "most four actions. Do not expose chain-of-thought. This does not replace human "
                "investigation. Return JSON matching: summary, probable_cause, "
                "recommended_actions, "
                "confidence (low|medium|high), limitations.\n"
                + json.dumps(incident.model_dump(mode="json"))[:6000]
            )
            response = await client.chat.completions.create(
                model=self.settings.azure_openai_deployment or "",
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": prompt}],
            )
            data = json.loads(response.choices[0].message.content or "{}")
            data["generated_by"] = "azure_openai"
            return IncidentSummary.model_validate(data)
        except Exception as exc:
            self.logger.warning(
                "Azure OpenAI summarization failed (%s); using local fallback",
                type(exc).__name__,
                extra={"event_name": "incident_summary_failed"},
            )
            return await self.fallback.summarize(incident)


def build_summarizer(settings: Settings, logger: logging.Logger) -> IncidentSummarizer:
    local = LocalIncidentSummarizer()
    if settings.enable_ai_summarizer and settings.ai_provider == "azure_openai":
        return AzureOpenAIIncidentSummarizer(settings, local, logger)
    return local
