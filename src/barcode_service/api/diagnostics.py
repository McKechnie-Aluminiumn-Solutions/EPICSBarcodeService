"""Read-only diagnostics API and the dashboard page that consumes it.

All routes are GET-only and never change service state. Access can be
limited to configured client networks (``BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS``)
or the whole feature disabled (``BARCODE_DIAGNOSTICS_ENABLED=false``).
"""

from __future__ import annotations

from importlib import resources
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from ..diagnostics import Caller, DiagnosticsCollector
from ..middleware import ip_in_networks, parse_networks
from .schemas import DiagnosticsLoad, DiagnosticsSummary, DiagnosticsTransactions, ErrorResponse

router = APIRouter(tags=["diagnostics"])

_DASHBOARD_ASSETS = {
    "diagnostics.css": "text/css; charset=utf-8",
    "diagnostics.js": "application/javascript; charset=utf-8",
}
_FORBIDDEN = {403: {"model": ErrorResponse, "description": "Client network not allowed"}}


def _collector(request: Request) -> DiagnosticsCollector:
    return request.app.state.diagnostics


def require_diagnostics_access(request: Request) -> None:
    allowed = request.app.state.diagnostics_networks
    if not allowed:
        return
    caller: Caller | None = request.scope.get("state", {}).get("caller")
    if caller is None or caller.source == "unknown" or not ip_in_networks(caller.id, allowed):
        raise HTTPException(status_code=403, detail="Diagnostics are not available from this network.")


Guard = Depends(require_diagnostics_access)


@router.get(
    "/api/diagnostics/summary",
    response_model=DiagnosticsSummary,
    summary="Uptime, request counters and servicing rate",
    responses=_FORBIDDEN,
    dependencies=[Guard],
)
def diagnostics_summary(request: Request) -> dict[str, object]:
    return _collector(request).summary()


@router.get(
    "/api/diagnostics/transactions",
    response_model=DiagnosticsTransactions,
    summary="Most recent workload transactions, newest first",
    responses={**_FORBIDDEN, 400: {"model": ErrorResponse}},
    dependencies=[Guard],
)
def diagnostics_transactions(
    request: Request,
    limit: Annotated[int | None, Query(ge=1, description="Rows to return; capped at the configured history limit.")] = None,
) -> dict[str, object]:
    collector = _collector(request)
    effective = collector.history_limit if limit is None else min(limit, collector.history_limit)
    items = collector.transactions(effective)
    return {
        "snapshot_at": collector.summary()["snapshot_at"],
        "limit": effective,
        "history_limit": collector.history_limit,
        "count": len(items),
        "transactions": items,
    }


@router.get(
    "/api/diagnostics/load",
    response_model=DiagnosticsLoad,
    summary="Rolling request load in 5-minute buckets",
    responses={**_FORBIDDEN, 400: {"model": ErrorResponse}},
    dependencies=[Guard],
)
def diagnostics_load(
    request: Request,
    hours: Annotated[int, Query(ge=1, le=24, description="Window length in hours (1-24).")] = 24,
) -> dict[str, object]:
    return _collector(request).load(hours)


def _asset(name: str) -> bytes:
    return resources.files("barcode_service.dashboard").joinpath(name).read_bytes()


@router.get("/diagnostics", response_class=HTMLResponse, summary="Diagnostics dashboard", include_in_schema=False, dependencies=[Guard])
def diagnostics_page() -> HTMLResponse:
    return HTMLResponse(_asset("index.html"), headers={"Cache-Control": "no-store"})


@router.get("/static/{name}", include_in_schema=False, dependencies=[Guard])
def dashboard_asset(name: str) -> Response:
    media_type = _DASHBOARD_ASSETS.get(name)
    if media_type is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return Response(_asset(name), media_type=media_type, headers={"Cache-Control": "no-store"})


def configure_diagnostics(app, settings) -> None:  # type: ignore[no-untyped-def]
    """Attach the collector and network allow-list to the application state."""
    app.state.diagnostics = DiagnosticsCollector(settings.diagnostics_history_limit)
    app.state.diagnostics_networks = parse_networks(settings.diagnostics_allowed_networks)
