"""Pydantic response models used for JSON endpoints and OpenAPI documentation."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(examples=["invalid_value"])
    message: str = Field(examples=["EAN-13 requires 12 digits (check digit computed) or 13 digits (check digit verified)."])
    param: str | None = Field(default=None, examples=["value"])


class ErrorResponse(BaseModel):
    error: ErrorDetail
    request_id: str


class FormatInfo(BaseModel):
    name: str
    display_name: str
    kind: str
    aliases: list[str]
    description: str
    value_rules: str
    default_scale: int
    supports_text: bool


class FormatsResponse(BaseModel):
    formats: list[FormatInfo]


class LegacyTypesResponse(BaseModel):
    supported_types: list[str]


class Base64ImageResponse(BaseModel):
    image: str = Field(description="Base64-encoded PNG image")
    media_type: str
    width: int
    height: int
    format: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, str]


class ServiceInfo(BaseModel):
    service: str
    version: str
    formats: list[str]
    endpoints: dict[str, str]


class DiagnosticsCounters(BaseModel):
    total: int
    successful: int
    failed: int


class DiagnosticsRate(BaseModel):
    window_seconds: int
    recent_requests: int
    recent_per_second: float
    lifetime_per_second: float


class DiagnosticsHistory(BaseModel):
    limit: int
    stored: int


class DiagnosticsSummary(BaseModel):
    snapshot_at: str
    started_at: str
    uptime_seconds: float
    process_id: int
    scope: str = Field(examples=["process-local"])
    requests: DiagnosticsCounters
    rate: DiagnosticsRate
    history: DiagnosticsHistory
    classification: dict[str, str]
    excluded_paths: list[str]
    excluded_prefixes: list[str]


class DiagnosticsCaller(BaseModel):
    id: str = Field(examples=["192.168.1.20"])
    source: str = Field(examples=["direct_ip", "trusted_proxy_ip", "unknown"])


class DiagnosticsTransaction(BaseModel):
    timestamp: str
    method: str
    path: str
    status: int
    success: bool
    duration_ms: float
    caller: DiagnosticsCaller
    request_id: str
    detail: dict[str, object]


class DiagnosticsTransactions(BaseModel):
    snapshot_at: str
    limit: int
    history_limit: int
    count: int
    transactions: list[DiagnosticsTransaction]


class DiagnosticsBucket(BaseModel):
    start: str
    total: int
    success: int
    failed: int


class DiagnosticsLoad(BaseModel):
    snapshot_at: str
    history_start: str
    bucket_seconds: int
    hours: int
    buckets: list[DiagnosticsBucket]
