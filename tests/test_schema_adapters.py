from typing import Literal

import pytest
from pydantic import BaseModel, Field

from app.services.ai_providers import (
    ProviderProbe,
    RequestAnalysisContent,
    SessionAnalysisContent,
)
from app.services.schema_adapters import (
    build_gemini_json_schema,
    build_groq_strict_schema,
    schema_summary,
    validate_groq_strict_schema,
)


class NestedItem(BaseModel):
    state: Literal["ok", "failed"]


class NestedOutput(BaseModel):
    items: list[NestedItem]
    note: str = Field(description="A short note")


@pytest.mark.parametrize("model", [ProviderProbe, RequestAnalysisContent, SessionAnalysisContent])
def test_gemini_schema_is_provider_specific_and_strips_metadata(
    model: type[BaseModel],
) -> None:
    schema = build_gemini_json_schema(model)

    assert schema["type"] == "object"
    assert set(schema["properties"]) == set(model.model_fields)
    assert "$defs" not in schema
    assert "title" not in str(schema)
    assert "additionalProperties" not in str(schema)
    assert "strict" not in schema
    assert "json_schema" not in schema


def test_gemini_probe_schema_keeps_required_shape() -> None:
    schema = build_gemini_json_schema(ProviderProbe)

    assert set(schema["required"]) == {"status", "provider", "summary"}
    assert schema["properties"]["status"] == {
        "type": "string",
        "enum": ["ok"],
    }


@pytest.mark.parametrize(
    "model", [ProviderProbe, RequestAnalysisContent, SessionAnalysisContent, NestedOutput]
)
def test_groq_schema_is_strict_and_valid(model: type[BaseModel]) -> None:
    schema = build_groq_strict_schema(model)

    validate_groq_strict_schema(schema)
    summary = schema_summary(schema, model.__name__)
    assert summary["root_type"] == "object"
    assert summary["open_object_count"] == 0
    assert summary["ref_count"] == 0
    assert set(schema["required"]) == set(schema["properties"])


def test_groq_nested_objects_are_closed_and_arrays_are_typed() -> None:
    schema = build_groq_strict_schema(NestedOutput)
    item_schema = schema["properties"]["items"]["items"]

    assert schema["properties"]["items"]["type"] == "array"
    assert item_schema["type"] == "object"
    assert item_schema["additionalProperties"] is False
    assert item_schema["required"] == ["state"]


@pytest.mark.parametrize(
    ("schema", "message"),
    [
        ({"type": "array", "items": {"type": "string"}}, "root"),
        (
            {
                "type": "object",
                "properties": {},
                "required": [],
            },
            "additionalProperties",
        ),
        (
            {
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": [],
                "additionalProperties": False,
            },
            "require every",
        ),
        (
            {
                "type": "object",
                "properties": {"values": {"type": "array"}},
                "required": ["values"],
                "additionalProperties": False,
            },
            "array items",
        ),
    ],
)
def test_groq_validator_rejects_invalid_schemas(schema: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        validate_groq_strict_schema(schema)


def test_schema_summary_is_safe_and_does_not_contain_full_schema() -> None:
    summary = schema_summary(build_groq_strict_schema(ProviderProbe), "ProviderProbe")

    assert summary["schema_name"] == "ProviderProbe"
    assert summary["property_count"] == 3
    assert "properties" not in summary
    assert "schema" not in summary
    serialized = str(summary).lower()
    assert "api_key" not in serialized
    assert "secret=" not in serialized
