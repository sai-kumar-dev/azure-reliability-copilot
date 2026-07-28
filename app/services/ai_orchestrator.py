import asyncio
import time
from collections import OrderedDict

from app.config import Settings
from app.services.ai_providers import (
    AnalysisProvider,
    GeminiAnalysisProvider,
    GroqAnalysisProvider,
    LocalAnalysisProvider,
    ProviderFailure,
)


class AnalysisOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.providers: dict[str, AnalysisProvider] = {
            "gemini": GeminiAnalysisProvider(settings),
            "groq": GroqAnalysisProvider(settings),
            "local": LocalAnalysisProvider(),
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
            "azure_openai": ["local"],
        }
        if requested not in chains:
            raise ValueError("unsupported provider")
        chain = chains[requested]
        if not self.settings.ai_allow_cloud_providers:
            chain = ["local"]
        attempted: list[str] = []
        reason = None
        started = time.perf_counter()
        for name in dict.fromkeys(chain):
            attempted.append(name)
            provider = self.providers[name]
            if name != "local" and self.cooldown_active(name):
                reason = "provider_disabled"
                continue
            try:
                if name == "local":
                    content = await provider.analyze(payload)
                else:
                    async with self.semaphore:
                        content = await provider.analyze(payload)
                result = {
                    **content.model_dump(),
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
                if cache_key:
                    self.cache[cache_key] = result
                    self.cache.move_to_end(cache_key)
                    while len(self.cache) > self.cache_limit:
                        self.cache.popitem(last=False)
                return dict(result)
            except ProviderFailure as exc:
                reason = exc.reason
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
