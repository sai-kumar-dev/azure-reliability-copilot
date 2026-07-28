import pytest
from pydantic import ValidationError

from app.config import Settings


def test_empty_secrets_are_none() -> None:
    settings = Settings(applicationinsights_connection_string="  ", _env_file=None)
    assert settings.applicationinsights_connection_string is None


def test_azure_ai_requires_complete_configuration() -> None:
    with pytest.raises(ValidationError):
        Settings(enable_ai_summarizer=True, ai_provider="azure_openai", _env_file=None)


def test_origins_are_parsed() -> None:
    assert Settings(
        cors_allowed_origins="https://a.test, https://b.test", _env_file=None
    ).allowed_origins == [
        "https://a.test",
        "https://b.test",
    ]
