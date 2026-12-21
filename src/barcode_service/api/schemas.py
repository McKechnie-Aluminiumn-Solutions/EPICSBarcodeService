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
