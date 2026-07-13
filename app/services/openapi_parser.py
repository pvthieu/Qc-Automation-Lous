from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

from app.api.schemas import ParsedEndpoint


HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def _load_spec(raw: bytes | str) -> dict[str, Any]:
    if isinstance(raw, bytes):
        text = raw.decode("utf-8")
    else:
        text = raw
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    try:
        import yaml

        return yaml.safe_load(text)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Unable to parse OpenAPI document: {exc}") from exc


def _example_from_schema(schema: dict[str, Any] | None) -> Any:
    if not schema:
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    schema_type = schema.get("type")
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if schema_type == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        return {k: _example_from_schema(v) for k, v in props.items()}
    if schema_type == "array":
        item = _example_from_schema(schema.get("items") or {})
        return [item] if item is not None else []
    if schema_type == "integer":
        return 1
    if schema_type == "number":
        return 1.0
    if schema_type == "boolean":
        return True
    if schema_type == "string":
        fmt = schema.get("format")
        if fmt == "uuid":
            return "00000000-0000-0000-0000-000000000001"
        if fmt == "date-time":
            return "2026-01-01T00:00:00Z"
        if fmt == "date":
            return "2026-01-01"
        if fmt == "email":
            return "user@example.com"
        return "string"
    return None


def _resolve_ref(spec: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        return {}
    node: Any = spec
    for part in ref[2:].split("/"):
        if not isinstance(node, dict):
            return {}
        node = node.get(part, {})
    return node if isinstance(node, dict) else {}


def _schema_of_body(spec: dict[str, Any], operation: dict[str, Any]) -> Any:
    body = operation.get("requestBody") or {}
    content = body.get("content") or {}
    for content_type in ("application/json", "application/x-www-form-urlencoded", "*/*"):
        media = content.get(content_type)
        if not media:
            continue
        schema = media.get("schema") or {}
        if "$ref" in schema:
            schema = _resolve_ref(spec, schema["$ref"])
        if "example" in media:
            return media["example"]
        return _example_from_schema(schema)
    return None


def _param_example(param: dict[str, Any]) -> Any:
    if "example" in param:
        return param["example"]
    schema = param.get("schema") or {}
    value = _example_from_schema(schema)
    return value if value is not None else f"REPLACE_{param.get('name')}"


def parse_openapi(raw: bytes | str) -> tuple[list[ParsedEndpoint], dict[str, Any], list[str]]:
    spec = _load_spec(raw)
    warnings: list[str] = []
    endpoints: list[ParsedEndpoint] = []
    paths = spec.get("paths") or {}
    param_examples: dict[str, dict[str, Any]] = {}

    if not paths:
        warnings.append("OpenAPI document has no paths.")

    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        shared_params = path_item.get("parameters") or []
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            if not isinstance(operation, dict):
                continue
            params = list(shared_params) + list(operation.get("parameters") or [])
            path_params: list[str] = []
            query_params: list[str] = []
            examples: dict[str, Any] = {"path": {}, "query": {}}
            for param in params:
                if not isinstance(param, dict):
                    continue
                if "$ref" in param:
                    param = _resolve_ref(spec, param["$ref"])
                name = param.get("name")
                location = param.get("in")
                if not name:
                    continue
                if location == "path":
                    path_params.append(name)
                    examples["path"][name] = _param_example(param)
                elif location == "query":
                    query_params.append(name)
                    examples["query"][name] = _param_example(param)

            has_body = "requestBody" in operation
            key = f"{method.upper()} {path}"
            param_examples[key] = examples
            endpoints.append(
                ParsedEndpoint(
                    path=path,
                    method=method.upper(),
                    summary=operation.get("summary") or operation.get("operationId"),
                    operation_id=operation.get("operationId"),
                    path_params=path_params,
                    query_params=query_params,
                    has_body=has_body,
                    tags=list(operation.get("tags") or []),
                )
            )

    info = spec.get("info") or {}
    meta = {
        "title": info.get("title"),
        "version": info.get("version"),
        "servers": spec.get("servers") or [],
        "raw_spec": spec,
        "param_examples": param_examples,
    }
    return endpoints, meta, warnings


def default_host_from_spec(meta: dict[str, Any]) -> str:
    servers = meta.get("servers") or []
    if servers and isinstance(servers[0], dict) and servers[0].get("url"):
        return str(servers[0]["url"]).rstrip("/")
    return "http://localhost:8000"


def build_body_examples(spec: dict[str, Any], endpoints: list[ParsedEndpoint]) -> dict[str, Any]:
    """Map method+path -> sample body for template export."""
    examples: dict[str, Any] = {}
    paths = spec.get("paths") or {}
    for ep in endpoints:
        path_item = paths.get(ep.path) or {}
        operation = path_item.get(ep.method.lower()) or {}
        if not operation:
            continue
        body = _schema_of_body(spec, operation)
        if body is not None:
            examples[f"{ep.method} {ep.path}"] = body
    return examples


def fill_path(path: str, params: dict[str, Any]) -> str:
    result = path
    for key, value in params.items():
        result = result.replace("{" + key + "}", str(value))
    return result


def join_url(host: str, path: str) -> str:
    return urljoin(host.rstrip("/") + "/", path.lstrip("/"))
