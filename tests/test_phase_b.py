from pathlib import Path

import pytest

from app.config import Settings
from app.services.ai_orchestrator import AnalysisOrchestrator
from app.services.ai_providers import AnalysisContent, ProviderFailure


class StubProvider:
    def __init__(self, name: str, failure: str | None = None) -> None:
        self.name, self.model, self.failure, self.calls = name, f"{name}-model", failure, 0

    async def analyze(self, payload: dict[str, object]) -> AnalysisContent:
        self.calls += 1
        if self.failure:
            raise ProviderFailure(self.failure)
        return AnalysisContent(
            overview="grounded",
            probable_cause="probable",
            evidence=["status_code=503"],
            recommended_actions=["inspect"],
            confidence="medium",
            limitations=["advisory"],
        )


@pytest.mark.asyncio
async def test_cache_reuse_and_force_refresh() -> None:
    orchestrator = AnalysisOrchestrator(Settings(enable_azure_monitor=False, _env_file=None))
    local = StubProvider("local")
    orchestrator.providers["local"] = local
    first = await orchestrator.analyze({}, "local", "key")
    second = await orchestrator.analyze({}, "local", "key")
    assert first == second and local.calls == 1
    await orchestrator.analyze({}, "local", "key", force_refresh=True)
    assert local.calls == 2


@pytest.mark.asyncio
async def test_terminal_failure_opens_cooldown_and_skips_provider() -> None:
    settings = Settings(enable_azure_monitor=False, gemini_api_key="placeholder", _env_file=None)
    orchestrator = AnalysisOrchestrator(settings)
    gemini = StubProvider("gemini", "provider_rate_limited")
    local = StubProvider("local")
    orchestrator.providers.update(gemini=gemini, local=local)
    result = await orchestrator.analyze({}, "gemini")
    assert result["generated_by"] == "local"
    assert orchestrator.cooldown_active("gemini")
    await orchestrator.analyze({}, "gemini", force_refresh=True)
    assert gemini.calls == 1


@pytest.mark.asyncio
async def test_local_never_enters_cooldown() -> None:
    orchestrator = AnalysisOrchestrator(Settings(enable_azure_monitor=False, _env_file=None))
    assert not orchestrator.cooldown_active("local")


def test_frontend_console_contract() -> None:
    root = Path(__file__).parents[1] / "app" / "static"
    html = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "app.js").read_text(encoding="utf-8")
    for element_id in (
        "live-telemetry",
        "provider-selector",
        "auto-refresh",
        "request-rows",
        "request-dialog",
        "session-analysis",
        "request-analysis",
    ):
        assert f'id="{element_id}"' in html
    assert '<option value="local">Local only</option>' in html
    assert "/api/telemetry/session/analyze" in script
    assert "/analyze`" in script
    assert "/api/telemetry/export?format=json" in html
    assert "/api/telemetry/export?format=csv" in html
    assert "innerHTML" not in script
    assert "API_KEY" not in html + script


def test_polling_function_has_no_analysis_call() -> None:
    script = (Path(__file__).parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    polling_body = script.split("async function refreshTelemetry()", 1)[1].split(
        '$("#refresh-telemetry")', 1
    )[0]
    assert "/analyze" not in polling_body
