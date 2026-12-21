# syntax=docker/dockerfile:1.7
#
# EPICS Barcode Service - multi-stage build.
# Stage 1 installs pinned dependencies and the application into a virtualenv;
# stage 2 copies only that virtualenv onto a slim runtime image and runs as a
# non-root user.

ARG PYTHON_VERSION=3.13

# ---------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .

# ---------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

LABEL org.opencontainers.image.title="EPICS Barcode Service" \
      org.opencontainers.image.description="Stateless HTTP barcode image service" \
      org.opencontainers.image.source="https://github.com/william-glanville/EPICSBarcodeService" \
      org.opencontainers.image.licenses="Unlicense"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    BARCODE_HOST=0.0.0.0 \
    BARCODE_PORT=8000 \
    BARCODE_LOG_FORMAT=json

RUN groupadd --system --gid 10001 barcode \
    && useradd --system --uid 10001 --gid barcode --home-dir /nonexistent --shell /usr/sbin/nologin barcode

COPY --from=builder /opt/venv /opt/venv

USER barcode:barcode
WORKDIR /app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-m", "barcode_service.healthcheck"]

# Exec form so uvicorn is PID 1 and receives SIGTERM for graceful shutdown.
CMD ["python", "-m", "barcode_service"]
