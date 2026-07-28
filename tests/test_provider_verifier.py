from typing import Any

import pytest

from app.config import Settings
from app.services.ai_providers import (
    ProviderProbe,
    RequestAnalysisContent,
    SessionAnalysisContent,
)
from scripts import verify_ai_providers


@pytest.mark.parametrize("mode", ["text", "json"])
@pytest.mark.asyncio
async def test_verifier_selects_basic_mode(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []

    async def fake_basic(settings: Settings, selected_mode: str) -> None:
        called.append(selected_mode)

    monkeypatch.setattr(verify_ai_providers, "basic_gemini", fake_basic)
    settings = Settings(gemini_api_key="configured", enable_azure_monitor=False, _env_file=None)

    assert await verify_ai_providers.run("gemini", mode, False, settings) == 0
    assert called == [mode]


@pytest.mark.parametrize(
    ("mode", "expected_model"),
    [
        ("probe", ProviderProbe),
        ("request", RequestAnalysisContent),
        ("session", SessionAnalysisContent),
    ],
)
@pytest.mark.asyncio
async def test_verifier_selects_structured_model(
    mode: str,
    expected_model: type[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[type[object]] = []

    async def fake_generate(
        self: object, payload: dict[str, object], output_model: type[Any]
    ) -> object:
        called.append(output_model)
        return object()

    monkeypatch.setattr(
        verify_ai_providers.GeminiAnalysisProvider,
        "generate_structured",
        fake_generate,
    )
    settings = Settings(gemini_api_key="configured", enable_azure_monitor=False, _env_file=None)

    assert await verify_ai_providers.run("gemini", mode, False, settings) == 0
    assert called == [expected_model]


@pytest.mark.asyncio
async def test_explicit_provider_failure_is_nonzero_and_raw_error_is_hidden(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fail(settings: Settings, mode: str) -> None:
        raise RuntimeError("authentication failed secret-live-key raw body")

    monkeypatch.setattr(verify_ai_providers, "basic_groq", fail)
    settings = Settings(groq_api_key="secret-live-key", enable_azure_monitor=False, _env_file=None)

    assert await verify_ai_providers.run("groq", "text", False, settings) == 1
    output = capsys.readouterr().out
    assert "provider_authentication_failed" in output
    assert "secret-live-key" not in output
    assert "raw body" not in output


def test_verifier_schema_summary_has_counts_not_full_schema() -> None:
    summary = verify_ai_providers.summary_for("groq", "session")

    assert summary is not None
    assert summary["schema_name"] == "SessionAnalysisContent"
    assert summary["property_count"] == len(SessionAnalysisContent.model_fields)
    assert "properties" not in summary
