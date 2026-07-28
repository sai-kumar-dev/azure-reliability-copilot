from copy import deepcopy
from typing import Any, cast

from pydantic import BaseModel

ALLOWED = {
    "type",
    "properties",
    "required",
    "items",
    "enum",
    "const",
    "description",
    "anyOf",
}
REMOVED = {"$schema", "title", "default", "examples", "example", "serialization"}


def _resolve(node: Any, definitions: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_resolve(item, definitions) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = str(node["$ref"]).split("/")[-1]
        if name not in definitions:
            raise ValueError("broken local schema reference")
        return _resolve(deepcopy(definitions[name]), definitions)
    return {key: _resolve(value, definitions) for key, value in node.items() if key != "$defs"}


def _trim(node: Any) -> Any:
    if isinstance(node, list):
        return [_trim(item) for item in node]
    if not isinstance(node, dict):
        return node
    result: dict[str, Any] = {}
    for key, value in node.items():
        if key not in ALLOWED:
            continue
        if key == "const":
            result["enum"] = [_trim(value)]
            continue
        if key == "properties" and isinstance(value, dict):
            result[key] = {name: _trim(field) for name, field in value.items()}
        else:
            result[key] = _trim(value)
    return result


def build_gemini_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    raw = model.model_json_schema()
    return cast(dict[str, Any], _trim(_resolve(raw, raw.get("$defs", {}))))


def _close_objects(node: Any) -> Any:
    if isinstance(node, list):
        return [_close_objects(item) for item in node]
    if not isinstance(node, dict):
        return node
    result = {key: _close_objects(value) for key, value in node.items()}
    if result.get("type") == "object":
        properties = result.get("properties", {})
        result["additionalProperties"] = False
        result["required"] = list(properties)
    return result


def build_groq_strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    raw = model.model_json_schema()
    schema = _trim(_resolve(raw, raw.get("$defs", {})))
    schema = _close_objects(schema)
    validate_groq_strict_schema(schema)
    return cast(dict[str, Any], schema)


def validate_groq_strict_schema(schema: dict[str, Any]) -> None:
    if schema.get("type") != "object":
        raise ValueError("strict schema root must be an object")

    def visit(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item)
            return
        if not isinstance(node, dict):
            return
        if "$ref" in node:
            raise ValueError("broken local schema reference")
        if node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                raise ValueError("strict object must set additionalProperties=false")
            properties = node.get("properties", {})
            if set(node.get("required", [])) != set(properties):
                raise ValueError("strict object must require every property")
        if node.get("type") == "array" and not isinstance(node.get("items"), dict):
            raise ValueError("array items must have an explicit schema")
        if "enum" in node and "type" in node:
            expected = node["type"]
            if any(
                (expected == "string" and not isinstance(value, str))
                or (expected == "integer" and not isinstance(value, int))
                for value in node["enum"]
            ):
                raise ValueError("enum values do not match field type")
        for value in node.values():
            visit(value)

    visit(schema)


def schema_summary(schema: dict[str, Any], name: str) -> dict[str, Any]:
    counts = {"objects": 0, "open_objects": 0, "arrays": 0, "refs": 0}

    def visit(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item)
            return
        if not isinstance(node, dict):
            return
        if node.get("type") == "object":
            counts["objects"] += 1
            if node.get("additionalProperties") is not False:
                counts["open_objects"] += 1
        if node.get("type") == "array":
            counts["arrays"] += 1
        if "$ref" in node:
            counts["refs"] += 1
        for value in node.values():
            visit(value)

    visit(schema)
    return {
        "schema_name": name,
        "root_type": schema.get("type"),
        "property_count": len(schema.get("properties", {})),
        "required_count": len(schema.get("required", [])),
        "object_count": counts["objects"],
        "open_object_count": counts["open_objects"],
        "array_count": counts["arrays"],
        "ref_count": counts["refs"],
        "keywords_removed": sorted(REMOVED),
    }
