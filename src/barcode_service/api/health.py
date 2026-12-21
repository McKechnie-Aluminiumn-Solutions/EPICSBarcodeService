"""Liveness and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .. import __version__
from .schemas import HealthResponse, ReadinessResponse

router = APIRouter(tags=["operations"])

SERVICE_NAME = "epics-barcode-service"


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health() -> HealthResponse:
    return HealthResponse(status="ok", service=SERVICE_NAME, version=__version__)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    responses={503: {"model": ReadinessResponse, "description": "Not ready"}},
)
def ready(request: Request) -> JSONResponse:
    checks: dict[str, str] = dict(getattr(request.app.state, "readiness_checks", {}))
    ready_state = all(result == "ok" for result in checks.values()) and bool(checks)
    body = ReadinessResponse(status="ready" if ready_state else "not_ready", checks=checks)
    return JSONResponse(status_code=200 if ready_state else 503, content=body.model_dump())
