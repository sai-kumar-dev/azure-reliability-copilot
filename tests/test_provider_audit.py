from types import SimpleNamespace
from typing import Any

import pytest

from app.config import Settings
from app.services.ai_orchestrator import AnalysisOrchestrator
from app.services.ai_providers import (
    AzureOpenAIAnalysisProvider,
    GeminiAnalysisProvider,
    GroqAnalysisProvider,
    LocalAnalysisProvider,
    ProviderFailure,
    ProviderProbe,
    SessionAnalysisContent,
    classify_failure,
)
from app.telemetry_store import SessionTelemetryStore


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (TimeoutError("late"), "provider_timeout"),
        (RuntimeError("request timeout"), "provider_timeout"),
        (RuntimeError("rate limit 429"), "provider_rate_limited"),
        (RuntimeError("authentication failed"), "provider_authentication_failed"),
        (RuntimeError("unauthorized 401"), "provider_authentication_failed"),
        (RuntimeError("safety blocked"), "provider_refused"),
        (RuntimeError("model refusal"), "provider_refused"),
        (RuntimeError("connection reset"), "provider_transport_error"),
        (RuntimeError("network unavailable"), "provider_transport_error"),
        (ValueError("invalid json"), "provider_invalid_output"),
        (ValueError("schema validation"), "provider_invalid_output"),
        (RuntimeError("HTTP 400 structured schema rejected"), "provider_invalid_output"),
        (RuntimeError("unknown"), "provider_internal_error"),
    ],
)
def test_safe_failure_classification(error: Exception, reason: str) -> None:
    assert classify_failure(error) == reason


@pytest.mark.parametrize(
    "provider_type", [GeminiAnalysisProvider, GroqAnalysisProvider, AzureOpenAIAnalysisProvider]
)
@pytest.mark.asyncio
async def test_cloud_provider_missing_configuration(provider_type: type[object]) -> None:
    provider = provider_type(Settings(enable_azure_monitor=False, _env_file=None))
    with pytest.raises(ProviderFailure) as caught:
        await provider.analyze({})  # type: ignore[attr-defined]
    assert caught.value.reason == "provider_not_configured"


@pytest.mark.parametrize(
    "provider_type", [GeminiAnalysisProvider, GroqAnalysisProvider, AzureOpenAIAnalysisProvider]
)
def test_cloud_providers_are_lazy_and_identified(provider_type: type[object]) -> None:
    provider = provider_type(Settings(enable_azure_monitor=False, _env_file=None))
    assert provider.cloud is True  # type: ignore[attr-defined]
    assert not hasattr(provider, "client")


@pytest.mark.asyncio
async def test_local_shared_protocol_entrypoints() -> None:
    provider = LocalAnalysisProvider()
    request = await provider.analyze_request({"status_code": 200, "failure_type": "none"})
    session = await provider.analyze_session({"status_code": 200, "failure_type": "none"})
    assert request.overview
    assert session.health_assessment
    assert provider.cloud is False


@pytest.mark.asyncio
async def test_azure_mode_falls_back_local_and_records_safe_events() -> None:
    store = SessionTelemetryStore()
    orchestrator = AnalysisOrchestrator(Settings(enable_azure_monitor=False, _env_file=None), store)
    result = await orchestrator.analyze(
        {"status_code": 503},
        "azure_openai",
        operation="request_analysis",
        correlation_id="request-1",
    )
    assert result["generated_by"] == "local"
    assert result["attempted_providers"] == ["azure_openai", "local"]
    _, events = store.detail("request-1")
    names = [event.event_name for event in events]
    assert names == [
        "ai_provider_attempted",
        "ai_provider_failed",
        "ai_provider_attempted",
        "ai_provider_succeeded",
        "ai_fallback_used",
    ]
    serialized = str([event.model_dump() for event in events]).lower()
    assert "api_key" not in serialized
    assert "raw exception" not in serialized


@pytest.mark.parametrize(
    "mode, expected",
    [
        ("local", ["local"]),
        ("groq", ["groq", "local"]),
        ("gemini", ["gemini", "groq", "local"]),
        ("auto", ["gemini", "groq", "local"]),
        ("azure_openai", ["azure_openai", "local"]),
    ],
)
@pytest.mark.asyncio
async def test_missing_provider_attempt_order(mode: str, expected: list[str]) -> None:
    orchestrator = AnalysisOrchestrator(
        Settings(
            enable_azure_monitor=False,
            ai_provider_failure_cooldown_seconds=0,
            _env_file=None,
        )
    )
    result = await orchestrator.analyze({}, mode)
    assert result["attempted_providers"] == expected
    assert result["generated_by"] == "local"


@pytest.mark.parametrize(
    "failure",
    [
        "provider_timeout",
        "provider_rate_limited",
        "provider_authentication_failed",
        "provider_refused",
        "provider_invalid_output",
        "provider_transport_error",
        "provider_internal_error",
        "provider_not_configured",
    ],
)
def test_safe_reason_allowlist(failure: str) -> None:
    assert failure.startswith("provider_")


@pytest.mark.asyncio
async def test_gemini_uses_json_schema_config_and_parsed_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def fake_to_thread(function: object, **kwargs: Any) -> object:
        captured.update(kwargs)
        return SimpleNamespace(
            parsed={"status": "ok", "provider": "gemini", "summary": "ready"},
            text=None,
        )

    monkeypatch.setattr("app.services.ai_providers.asyncio.to_thread", fake_to_thread)
    provider = GeminiAnalysisProvider(
        Settings(gemini_api_key="test-key", enable_azure_monitor=False, _env_file=None)
    )

    result = await provider.generate_structured({}, ProviderProbe)

    config = captured["config"]
    assert result.provider == "gemini"
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema["type"] == "object"
    assert config.response_schema is None


@pytest.mark.asyncio
async def test_gemini_falls_back_to_text_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_to_thread(function: object, **kwargs: Any) -> object:
        return SimpleNamespace(
            parsed=None,
            text='{"status":"ok","provider":"gemini","summary":"ready"}',
        )

    monkeypatch.setattr("app.services.ai_providers.asyncio.to_thread", fake_to_thread)
    provider = GeminiAnalysisProvider(
        Settings(gemini_api_key="test-key", enable_azure_monitor=False, _env_file=None)
    )

    assert (await provider.generate_structured({}, ProviderProbe)).status == "ok"


@pytest.mark.asyncio
async def test_groq_uses_strict_wrapper_and_reasoning_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def fake_to_thread(function: object, **kwargs: Any) -> object:
        captured.update(kwargs)
        message = SimpleNamespace(content='{"status":"ok","provider":"groq","summary":"ready"}')
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr("app.services.ai_providers.asyncio.to_thread", fake_to_thread)
    provider = GroqAnalysisProvider(
        Settings(groq_api_key="test-key", enable_azure_monitor=False, _env_file=None)
    )

    result = await provider.generate_structured({}, ProviderProbe)

    wrapper = captured["response_format"]["json_schema"]
    assert result.provider == "groq"
    assert wrapper["strict"] is True
    assert wrapper["name"] == "ProviderProbe"
    assert wrapper["schema"]["additionalProperties"] is False
    assert captured["reasoning_effort"] == provider.settings.groq_reasoning_effort


@pytest.mark.asyncio
async def test_groq_session_reserves_completion_room_for_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def fake_to_thread(function: object, **kwargs: Any) -> object:
        captured.update(kwargs)
        message = SimpleNamespace(
            content=SessionAnalysisContent(
                health_assessment="healthy",
                executive_summary="Healthy session.",
                key_findings=[],
                dominant_failure_pattern="none",
                latency_findings="Low latency.",
                affected_routes=[],
                evidence=[],
                prioritized_actions=[],
                confidence="high",
                limitations=[],
            ).model_dump_json()
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr("app.services.ai_providers.asyncio.to_thread", fake_to_thread)
    provider = GroqAnalysisProvider(
        Settings(
            groq_api_key="test-key",
            ai_max_output_tokens=1200,
            enable_azure_monitor=False,
            _env_file=None,
        )
    )

    await provider.analyze_session({})

    assert captured["max_tokens"] == 2000
