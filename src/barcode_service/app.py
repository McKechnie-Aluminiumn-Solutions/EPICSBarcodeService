"""FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import diagnostics, health, routes
from .api.schemas import ServiceInfo
from .barcodes import format_names, generate_barcode
from .config import Settings, load_settings
from .errors import register_exception_handlers
from .logging_config import configure_logging
from .middleware import RequestContextMiddleware

logger = logging.getLogger("barcode_service")

DESCRIPTION = """
Stateless HTTP service that renders barcode images on demand.

Request `GET /barcode?value=...&format=...` and embed the URL directly in an
HTML `<img>` element or a reporting tool image control. Use `GET /formats` to
discover supported symbologies and their value rules.
"""


def run_self_test(settings: Settings) -> dict[str, str]:
    """Render a tiny barcode of each kind to prove the rendering stack works."""
    checks: dict[str, str] = {}
    for name, value in (("code128", "READY"), ("qr", "READY")):
        try:
            generate_barcode(value, name, settings, scale=1, height=40, show_text=False)
            checks[f"render_{name}"] = "ok"
        except Exception as exc:  # pragma: no cover - only on broken installs
            logger.exception("startup self-test failed for %s", name)
            checks[f"render_{name}"] = f"failed: {exc.__class__.__name__}"
    return checks


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.readiness_checks = run_self_test(settings)
        ready = all(v == "ok" for v in app.state.readiness_checks.values())
        logger.info(
            "barcode service started",
            extra={"version": __version__, "ready": ready, "formats": ",".join(format_names())},
        )
        logger.debug("effective settings", extra=settings.summary())
        yield
        logger.info("barcode service stopped")

    app = FastAPI(
        title="EPICS Barcode Service",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        root_path=settings.root_path,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.readiness_checks = {}
    diagnostics.configure_diagnostics(app, settings)

    register_exception_handlers(app)
    app.add_middleware(
        RequestContextMiddleware,
        access_log=settings.access_log,
        collector=app.state.diagnostics,
        trusted_proxies=settings.trusted_proxies,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "HEAD", "OPTIONS"],
            allow_headers=["*"],
        )

    app.include_router(health.router)
    app.include_router(routes.router)
    if settings.diagnostics_enabled:
        app.include_router(diagnostics.router)

    @app.get("/", response_model=ServiceInfo, summary="Service descriptor", tags=["metadata"])
    def root() -> ServiceInfo:
        endpoints = {
            "barcode": "/barcode?value=EPICS-0001&format=code128",
            "legacy_generate": "/generate?data=EPICS-0001&type=code128",
            "formats": "/formats",
            "health": "/health",
            "ready": "/ready",
        }
        if settings.diagnostics_enabled:
            endpoints["diagnostics"] = "/diagnostics"
            endpoints["diagnostics_api"] = "/api/diagnostics/summary"
        if settings.docs_enabled:
            endpoints["docs"] = "/docs"
            endpoints["openapi"] = "/openapi.json"
        return ServiceInfo(
            service=health.SERVICE_NAME,
            version=__version__,
            formats=format_names(),
            endpoints=endpoints,
        )

    return app
