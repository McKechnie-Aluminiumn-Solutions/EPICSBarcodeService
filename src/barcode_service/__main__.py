"""Command-line entry point: ``python -m barcode_service``."""

from __future__ import annotations

import sys

import uvicorn

from .config import ConfigurationError, load_settings
from .logging_config import configure_logging


def main() -> int:
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    configure_logging(settings)
    uvicorn.run(
        "barcode_service.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        log_config=None,
        access_log=False,
        # Forwarded headers are evaluated by RequestContextMiddleware against
        # BARCODE_TRUSTED_PROXIES; uvicorn's own handling is disabled so the
        # original TCP peer stays visible for caller identification.
        proxy_headers=False,
        timeout_graceful_shutdown=settings.graceful_timeout,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
