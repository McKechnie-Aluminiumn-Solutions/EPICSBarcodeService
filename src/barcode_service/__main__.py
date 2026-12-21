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
        proxy_headers=True,
        timeout_graceful_shutdown=settings.graceful_timeout,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
