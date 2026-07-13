from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class EndpointOverride(BaseModel):
    path: str
    method: str
    enabled: bool = True
    weight: int = Field(default=1, ge=1, le=1000)
    expected_status: int | None = 200
    path_params: dict[str, Any] = Field(default_factory=dict)
    query_params: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any | None = None
    summary: str | None = None
    operation_id: str | None = None


class AuthConfig(BaseModel):
    type: Literal["none", "bearer", "api_key_header", "api_key_query"] = "none"
    token: str | None = None
    # One token per Locust virtual user (round-robin if users > len(tokens)).
    tokens: list[str] = Field(default_factory=list)
    header_name: str = "Authorization"
    query_name: str = "api_key"


class LoadConfig(BaseModel):
    users: int = Field(default=10, ge=1, le=100_000)
    spawn_rate: float = Field(default=2.0, gt=0)
    run_time: str = Field(default="1m", description="Locust duration, e.g. 30s, 5m, 1h")
    host: str = Field(default="http://localhost:8000")


class ScenarioTemplate(BaseModel):
    version: str = "1.0"
    name: str = "qc-scenario"
    description: str = "Fill host, auth, load settings and endpoint overrides, then import."
    openapi_title: str | None = None
    openapi_version: str | None = None
    auth: AuthConfig = Field(default_factory=AuthConfig)
    load: LoadConfig = Field(default_factory=LoadConfig)
    global_headers: dict[str, str] = Field(default_factory=dict)
    endpoints: list[EndpointOverride] = Field(default_factory=list)


class ParsedEndpoint(BaseModel):
    path: str
    method: str
    summary: str | None = None
    operation_id: str | None = None
    path_params: list[str] = Field(default_factory=list)
    query_params: list[str] = Field(default_factory=list)
    has_body: bool = False
    tags: list[str] = Field(default_factory=list)


class ImportOpenApiResponse(BaseModel):
    scenario_id: str
    title: str | None
    version: str | None
    endpoint_count: int
    endpoints: list[ParsedEndpoint]
    warnings: list[str] = Field(default_factory=list)


class RunTestRequest(BaseModel):
    scenario_id: str | None = None
    template: ScenarioTemplate | None = None


class JobStatus(BaseModel):
    job_id: str
    status: Literal["pending", "running", "completed", "failed", "stopped"]
    message: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    config: LoadConfig | None = None


class EndpointMetric(BaseModel):
    name: str
    method: str
    path: str
    requests: int = 0
    failures: int = 0
    median_ms: float = 0
    p95_ms: float = 0
    p99_ms: float = 0
    rps: float = 0
    fail_ratio: float = 0


class MetricsSnapshot(BaseModel):
    job_id: str
    status: str
    elapsed_sec: float = 0
    current_users: int = 0
    total_requests: int = 0
    total_failures: int = 0
    rps: float = 0
    fail_ratio: float = 0
    median_ms: float = 0
    p95_ms: float = 0
    p99_ms: float = 0
    min_ms: float = 0
    max_ms: float = 0
    endpoints: list[EndpointMetric] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)
