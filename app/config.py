from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "Azure Reliability Copilot"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    applicationinsights_connection_string: str | None = None
    otel_service_name: str = "azure-reliability-copilot"
    enable_azure_monitor: bool = True
    enable_ai_summarizer: bool = False
    enable_ai_analysis: bool = True
    ai_primary_provider: str = "gemini"
    ai_secondary_provider: str = "groq"
    ai_final_fallback_provider: str = "local"
    ai_allow_cloud_providers: bool = True
    ai_max_input_chars: int = 12000
    ai_max_evidence_items: int = 20
    ai_max_output_tokens: int = 1200
    ai_max_concurrent_requests: int = 2
    ai_provider_failure_cooldown_seconds: int = 60
    ai_include_provider_diagnostics: bool = False
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.6-flash"
    gemini_timeout_seconds: float = 12
    gemini_temperature: float = 0.1
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 10
    groq_temperature: float = 0.1
    groq_reasoning_effort: str = "low"
    enable_azure_openai: bool = False
    session_max_events: int = 1000
    session_max_requests: int = 500
    session_poll_interval_seconds: float = 2
    ai_provider: Literal["local", "azure_openai"] = "local"
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_deployment: str | None = None
    azure_openai_api_version: str | None = None
    simulated_payment_timeout_ms: int = 500
    simulated_slow_request_ms: int = 1200
    cors_allowed_origins: str = ""

    @field_validator(
        "applicationinsights_connection_string",
        "azure_openai_endpoint",
        "azure_openai_api_key",
        "azure_openai_deployment",
        "azure_openai_api_version",
        "gemini_api_key",
        "groq_api_key",
        mode="before",
    )
    @classmethod
    def empty_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("simulated_payment_timeout_ms", "simulated_slow_request_ms")
    @classmethod
    def delay_is_sane(cls, value: int) -> int:
        if not 0 <= value <= 30_000:
            raise ValueError("simulation delays must be between 0 and 30000 ms")
        return value

    @model_validator(mode="after")
    def validate_ai(self) -> "Settings":
        if self.enable_ai_summarizer and self.ai_provider == "azure_openai":
            required = (
                self.azure_openai_endpoint,
                self.azure_openai_api_key,
                self.azure_openai_deployment,
                self.azure_openai_api_version,
            )
            if not all(required):
                raise ValueError("Azure OpenAI configuration is incomplete")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
