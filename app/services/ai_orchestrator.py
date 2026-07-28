import asyncio
import time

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

    async def analyze(self, payload: dict[str, object], requested: str) -> dict[str, object]:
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
            try:
                if name == "local":
                    content = await provider.analyze(payload)
                else:
                    async with self.semaphore:
                        content = await provider.analyze(payload)
                return {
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
            except ProviderFailure as exc:
                reason = exc.reason
        raise RuntimeError("local analysis unavailable")
