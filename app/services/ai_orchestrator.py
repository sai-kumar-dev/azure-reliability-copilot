import asyncio
import logging
import time
from collections import OrderedDict

from app.config import Settings
from app.services.ai_providers import (
    AnalysisProvider,
    AzureOpenAIAnalysisProvider,
    GeminiAnalysisProvider,
    GroqAnalysisProvider,
    LocalAnalysisProvider,
    ProviderFailure,
)
from app.telemetry_store import SessionTelemetryStore


class AnalysisOrchestrator:
    def __init__(
        self,
        settings: Settings,
        store: SessionTelemetryStore | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.logger = logger
        self.providers: dict[str, AnalysisProvider] = {
            "gemini": GeminiAnalysisProvider(settings),
            "groq": GroqAnalysisProvider(settings),
            "local": LocalAnalysisProvider(),
            "azure_openai": AzureOpenAIAnalysisProvider(settings),
        }
        self.semaphore = asyncio.Semaphore(settings.ai_max_concurrent_requests)
        self.cooldowns: dict[str, float] = {}
        self.cache: OrderedDict[str, dict[str, object]] = OrderedDict()
        self.cache_limit = 128

    def cooldown_active(self, provider: str) -> bool:
        until = self.cooldowns.get(provider, 0)
        if until <= time.monotonic():
            self.cooldowns.pop(provider, None)
            return False
        return True

    def clear_cache(self) -> None:
        self.cache.clear()

    async def analyze(
        self,
        payload: dict[str, object],
        requested: str,
        cache_key: str | None = None,
        force_refresh: bool = False,
        operation: str = "analysis",
        correlation_id: str = "-",
    ) -> dict[str, object]:
        if cache_key and not force_refresh and cache_key in self.cache:
            return dict(self.cache[cache_key])
        chains = {
            "auto": ["gemini", "groq", "local"],
            "gemini": ["gemini", "groq", "local"],
            "groq": ["groq", "local"],
            "local": ["local"],
            "configured": [
                self.settings.ai_primary_provider,
                self.settings.ai_secondary_provider,
                "local",
            ],
            "azure_openai": ["azure_openai", "local"],
        }
        if requested not in chains:
            raise ValueError("unsupported provider")
        chain = chains[requested]
        if not self.settings.ai_allow_cloud_providers:
            chain = ["local"]
        attempted: list[str] = []
        reason = None
        diagnostic: dict[str, object] | None = None
        started = time.perf_counter()
        for name in dict.fromkeys(chain):
            attempted.append(name)
            provider = self.providers[name]
            if self.store:
                self.store.record(
                    "ai_provider_attempted",
                    correlation_id,
                    "AI provider attempted",
                    operation=operation,
                    metadata={"provider": name, "model": provider.model},
                    increment_revision=False,
                )
            if name != "local" and self.cooldown_active(name):
                reason = "provider_disabled"
                continue
            try:

                async def dispatch(provider: AnalysisProvider = provider) -> object:
                    if operation == "session_analysis":
                        return await provider.analyze_session(payload)
                    if operation == "request_analysis":
                        return await provider.analyze_request(payload)
                    return await provider.analyze(payload)

                if name == "local":
                    content = await dispatch()
                else:
                    async with self.semaphore:
                        content = await dispatch()
                result = {
                    **content.model_dump(),  # type: ignore[attr-defined]
                    "requested_provider": requested,
                    "attempted_providers": attempted,
                    "generated_by": name,
                    "model": provider.model,
                    "fallback_used": name != chain[0],
                    "fallback_reason": reason,
                    "provider_latency_ms": round((time.perf_counter() - started) * 1000, 2),
                    "total_latency_ms": round((time.perf_counter() - started) * 1000, 2),
                    "cloud_used": name != "local",
                }
                if (
                    diagnostic
                    and self.settings.ai_include_provider_diagnostics
                    and self.settings.app_env == "development"
                ):
                    result["provider_diagnostic"] = diagnostic
                if cache_key:
                    self.cache[cache_key] = result
                    self.cache.move_to_end(cache_key)
                    while len(self.cache) > self.cache_limit:
                        self.cache.popitem(last=False)
                if self.store:
                    self.store.record(
                        "ai_provider_succeeded",
                        correlation_id,
                        "AI provider succeeded",
                        operation=operation,
                        metadata={"provider": name, "model": provider.model},
                        increment_revision=False,
                    )
                    if name != chain[0]:
                        self.store.record(
                            "ai_fallback_used",
                            correlation_id,
                            "AI fallback used",
                            operation=operation,
                            metadata={"provider": name, "reason": reason or "local_selected"},
                            increment_revision=False,
                        )
                return dict(result)
            except ProviderFailure as exc:
                reason = exc.reason
                diagnostic = {
                    "category": exc.reason,
                    "exception_type": exc.exception_type or "ProviderFailure",
                    "http_status": exc.http_status,
                }
                if self.logger:
                    self.logger.warning(
                        "AI provider failed",
                        extra={
                            "event_name": "ai_provider_failed",
                            "provider": name,
                            "model": provider.model,
                            "operation": operation,
                            "fallback_reason": exc.reason,
                            "exception_type": exc.exception_type or "ProviderFailure",
                            "http_status": exc.http_status,
                            "input_size_chars": len(str(payload)),
                            "schema_name": (
                                "SessionAnalysisContent"
                                if operation == "session_analysis"
                                else "RequestAnalysisContent"
                            ),
                        },
                    )
                if self.store:
                    self.store.record(
                        "ai_provider_failed",
                        correlation_id,
                        "AI provider failed",
                        operation=operation,
                        metadata={
                            "provider": name,
                            "reason": exc.reason,
                            "exception_type": exc.exception_type or "ProviderFailure",
                            "http_status": exc.http_status,
                        },
                        increment_revision=False,
                    )
                if name != "local" and exc.reason in {
                    "provider_authentication_failed",
                    "provider_rate_limited",
                    "provider_transport_error",
                    "provider_not_configured",
                }:
                    self.cooldowns[name] = (
                        time.monotonic() + self.settings.ai_provider_failure_cooldown_seconds
                    )
        raise RuntimeError("local analysis unavailable")
