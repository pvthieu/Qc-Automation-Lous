from __future__ import annotations

from typing import Any

from app.api.schemas import (
    AuthConfig,
    EndpointOverride,
    LoadConfig,
    ParsedEndpoint,
    ScenarioTemplate,
)
from app.services.openapi_parser import build_body_examples, default_host_from_spec


def endpoints_to_overrides(
    endpoints: list[ParsedEndpoint],
    body_examples: dict[str, Any] | None = None,
    param_examples: dict[str, dict[str, Any]] | None = None,
) -> list[EndpointOverride]:
    body_examples = body_examples or {}
    param_examples = param_examples or {}
    overrides: list[EndpointOverride] = []
    for ep in endpoints:
        key = f"{ep.method} {ep.path}"
        examples = param_examples.get(key) or {}
        path_params = {
            name: (examples.get("path") or {}).get(name, f"REPLACE_{name}")
            for name in ep.path_params
        }
        query_params = {
            name: (examples.get("query") or {}).get(name, f"REPLACE_{name}")
            for name in ep.query_params
        }
        overrides.append(
            EndpointOverride(
                path=ep.path,
                method=ep.method,
                enabled=ep.method.upper() == "GET",
                weight=1,
                expected_status=200,
                path_params=path_params,
                query_params=query_params,
                body=body_examples.get(key),
                summary=ep.summary,
                operation_id=ep.operation_id,
            )
        )
    return overrides


def build_template(
    endpoints: list[ParsedEndpoint],
    meta: dict[str, Any],
    name: str | None = None,
) -> ScenarioTemplate:
    spec = meta.get("raw_spec") or {}
    bodies = build_body_examples(spec, endpoints) if spec else {}
    host = default_host_from_spec(meta)
    return ScenarioTemplate(
        name=name or (meta.get("title") or "qc-scenario"),
        description=(
            "Fill load.host, auth, and endpoint path_params/query_params/body. "
            "Set enabled=true for endpoints to include. Weights control relative traffic."
        ),
        openapi_title=meta.get("title"),
        openapi_version=meta.get("version"),
        auth=AuthConfig(),
        load=LoadConfig(host=host),
        global_headers={"Accept": "application/json"},
        endpoints=endpoints_to_overrides(
            endpoints,
            bodies,
            meta.get("param_examples") or {},
        ),
    )


def template_to_json_dict(template: ScenarioTemplate) -> dict[str, Any]:
    return template.model_dump(mode="json")
