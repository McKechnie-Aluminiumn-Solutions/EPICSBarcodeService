# Deployment Guide

## Prerequisites

| Deployment | Requirements |
|---|---|
| Docker (recommended) | Docker Engine 24+ with Compose v2 (`docker compose version`). Validated with Docker 29.10 / Compose 5.8. |
| Local / bare metal | Python 3.12 or newer, `pip`. Validated with Python 3.13 on Windows. No native libraries are needed. |

The container image is based on `python:3.13-slim` and is about 285 MB.

## Local deployment (no Docker)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps .
python -m barcode_service
```

The server listens on `0.0.0.0:8000`. Configure with `BARCODE_*` environment
variables (below). To run as a service use your platform's supervisor
(systemd, NSSM, Windows Service wrapper) and run `python -m barcode_service`
from the virtual environment; it logs to stdout and exits cleanly on
SIGTERM/CTRL+C.

## Docker image build

```bash
docker build -t epics-barcode-service:1.0.0 .
```

The build is multi-stage: dependencies from `requirements.txt` (exact pins)
and the application are installed into `/opt/venv` in a builder stage; only
that virtualenv is copied to the runtime stage. The runtime:

- runs as user `barcode` (uid/gid 10001), not root;
- has `HEALTHCHECK` calling `python -m barcode_service.healthcheck`
  (`GET /health` on the configured port, stdlib only);
- uses exec-form `CMD` so Uvicorn is PID 1 and receives `SIGTERM` directly;
- sets `BARCODE_LOG_FORMAT=json` by default so `docker logs` emits JSON lines;
- writes nothing to disk and works with a read-only root filesystem.

Override the Python base with `--build-arg PYTHON_VERSION=3.12` if required.

## Docker Compose deployment

```bash
cp .env.example .env        # optional: adjust ports / limits
docker compose up -d --build
docker compose ps            # STATUS should become "Up ... (healthy)" within ~10 s
curl -fsS http://localhost:8099/health
curl -fsS -o test.png "http://localhost:8099/barcode?value=EPICS-0001&format=code128"
```

`compose.yaml` defines a single `barcode` service with:

| Setting | Value | Purpose |
|---|---|---|
| `ports` | `${BARCODE_PUBLISHED_PORT:-8099}:8000` | Host port 8099 by default (configurable); container port is fixed at 8000 |
| `restart` | `unless-stopped` | Survives daemon/host restarts |
| `healthcheck` | every 30 s, 5 s timeout, 10 s start period, 3 retries | Feeds `docker compose ps` / orchestrator health |
| `stop_grace_period` | 15 s | Time allowed for in-flight requests on `SIGTERM` |
| `read_only`, `tmpfs: /tmp` | yes | Immutable container filesystem |
| `cap_drop: ALL`, `no-new-privileges` | yes | Least privilege |
| `deploy.resources.limits` | 1 CPU / 256 MB (overridable) | Bound resource usage |
| `logging` | json-file, 10 MB x 5 | Log rotation |

No volumes are defined; the service is stateless.

Run without the build step against a pre-built/pushed image by setting
`BARCODE_IMAGE_TAG` and running `docker compose up -d --no-build`.

## Environment variables

All variables are optional. Invalid values stop startup with exit code 2 and
a `Configuration error:` message.

| Variable | Default | Description |
|---|---|---|
| `BARCODE_HOST` | `0.0.0.0` | Bind address |
| `BARCODE_PORT` | `8000` | Listen port (1-65535). Also used by the health check |
| `BARCODE_WORKERS` | `1` | Uvicorn worker processes |
| `BARCODE_ROOT_PATH` | empty | Path prefix when served behind a reverse proxy (e.g. `/barcode-service`); affects OpenAPI/docs URLs |
| `BARCODE_GRACEFUL_TIMEOUT` | `10` | Seconds Uvicorn waits for in-flight requests on shutdown |
| `BARCODE_DOCS_ENABLED` | `true` | Serve `/docs`, `/redoc`, `/openapi.json` |
| `BARCODE_CORS_ORIGINS` | empty | Comma-separated browser origins allowed to `fetch()` images |
| `BARCODE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `BARCODE_LOG_FORMAT` | `text` (`json` in the image) | Log line format |
| `BARCODE_ACCESS_LOG` | `true` | Emit one log line per request |
| `BARCODE_MAX_VALUE_LENGTH` | `1024` | Maximum `value` length in characters |
| `BARCODE_MIN_SCALE` / `BARCODE_MAX_SCALE` | `1` / `20` | Allowed `scale` range |
| `BARCODE_MIN_HEIGHT` / `BARCODE_MAX_HEIGHT` | `10` / `1000` | Allowed `height` range (exact image height in pixels; a symbol's own minimum may be higher) |
| `BARCODE_DEFAULT_HEIGHT` | `100` | Image height for linear symbologies when `height` is omitted |
| `BARCODE_MAX_WIDTH` | `10000` | Maximum `width` request (exact image width in pixels; minimum is 1 and a symbol's own minimum may be higher) |
| `BARCODE_MAX_IMAGE_PIXELS` | `25000000` | Maximum width x height of any generated image |
| `BARCODE_CACHE_MAX_AGE` | `3600` | `Cache-Control` max-age in seconds; `0` sends `no-store` |
| `BARCODE_TRUSTED_PROXIES` | `127.0.0.1` | Comma-separated IPs/CIDRs of reverse proxies whose `X-Forwarded-For`/`X-Forwarded-Proto` are trusted. Any other peer's forwarded headers are ignored. |
| `BARCODE_DIAGNOSTICS_ENABLED` | `true` | Serve the read-only `/diagnostics` dashboard and `/api/diagnostics/*` endpoints. `false` removes the routes (404). Request accounting still runs in memory either way. |
| `BARCODE_DIAGNOSTICS_HISTORY_LIMIT` | `100` | Number of most recent workload transactions kept in memory (10-10000) and the cap for the API `limit` parameter |
| `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` | empty | Comma-separated IPs/CIDRs allowed to read diagnostics (dashboard, assets and API). Empty = any client. Others get `403 forbidden`. |

Compose-only variables (read by `compose.yaml`, not the application):
`BARCODE_PUBLISHED_PORT`, `BARCODE_IMAGE_TAG`, `BARCODE_CPU_LIMIT`,
`BARCODE_MEMORY_LIMIT`. Variables not listed in `compose.yaml` (such as the
diagnostics ones) can still be passed through a `.env` file by adding them to
the `environment:` block, or with `docker run -e`.

## Port configuration

- **Compose**: the default host port is **8099** (`8099:8000`). Change the
  host side with `BARCODE_PUBLISHED_PORT=9000` in `.env` or the shell. The
  container keeps listening on 8000.
- **`docker run`**: `docker run -p 9000:8000 epics-barcode-service:1.0.0`.
- **Local**: `BARCODE_PORT=9000 python -m barcode_service`.

## Reverse proxy

When publishing under a path prefix (e.g. `https://intranet/barcodes/`), set
`BARCODE_ROOT_PATH=/barcodes`, have the proxy send
`X-Forwarded-For`/`X-Forwarded-Proto`, and list the proxy's address in
`BARCODE_TRUSTED_PROXIES` (e.g. `BARCODE_TRUSTED_PROXIES=172.18.0.10`).
Forwarded headers from any other address are ignored, so without this
setting the diagnostics caller column shows the proxy's address labelled
`direct`. A TLS-terminating proxy is the recommended place to add
authentication if the service must be exposed beyond the trusted network.

Note for Docker: the TCP peer seen by the container is whatever address the
Docker network/NAT presents (the bridge gateway on Docker Desktop, the real
LAN address on most Linux hosts with the default iptables publishing). Check
the `caller` column against a known client before relying on it.

## Diagnostics access

The dashboard exposes uptime, request counts, durations and **caller IP
addresses**. By default it is readable by any client that can reach the
service - the same trust model the barcode API already has (no
authentication, see [Network trust boundary](#network-trust-boundary)).
Options, in increasing strictness:

1. Leave the default on a trusted internal network.
2. `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS=10.20.0.0/16,192.168.1.50` - only
   those client networks can open `/diagnostics` and `/api/diagnostics/*`
   (evaluated on the resolved caller address, so it also works behind a
   trusted proxy).
3. Put an authenticating reverse proxy in front of `/diagnostics` and
   `/api/diagnostics`.
4. `BARCODE_DIAGNOSTICS_ENABLED=false` to remove the routes entirely.

Diagnostics data is in-memory and per process: it resets on restart and,
with `BARCODE_WORKERS>1`, each worker reports only its own share.

## Health verification

```bash
# Compose deployment (host port 8099); use 8000 for a local python -m barcode_service run
curl -fsS http://localhost:8099/health   # {"status":"ok","service":"epics-barcode-service","version":"1.0.0"}
curl -fsS http://localhost:8099/ready    # {"status":"ready","checks":{"render_code128":"ok","render_qr":"ok"}}
docker inspect --format '{{.State.Health.Status}}' epics-barcode-service   # healthy
```

Use `/health` for liveness and `/ready` for readiness/traffic gating.

## Upgrade procedure

1. Review the changelog/commit log and `documentation/api-reference.md` for
   contract changes.
2. Build or pull the new image: `docker compose build` (or set
   `BARCODE_IMAGE_TAG`).
3. Recreate the container: `docker compose up -d`. Compose stops the old
   container (graceful, up to 15 s) and starts the new one; downtime is a few
   seconds. For zero downtime run two instances behind a proxy and upgrade
   one at a time.
4. Verify: `docker compose ps` shows `healthy`; fetch a barcode and check it.
5. Remove the old image when satisfied: `docker image prune`.

## Rollback

Images are immutable; roll back by starting the previous tag:

```bash
BARCODE_IMAGE_TAG=1.0.0 docker compose up -d --no-build
```

Keep at least one previous tag available locally or in your registry. There
is no data migration to reverse.

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `Configuration error: ...` on start, exit code 2 | Invalid `BARCODE_*` value | Fix the variable named in the message |
| Container restarts repeatedly | Startup failure | `docker compose logs barcode` |
| Status `unhealthy` | `/health` not answering on `BARCODE_PORT` | Confirm port not overridden inconsistently; check logs |
| `/ready` returns 503 | Render self-test failed (broken install) | Rebuild the image; check logs for `startup self-test failed` |
| `Bind for 0.0.0.0:8000 failed: port is already allocated` | Host port in use | Set `BARCODE_PUBLISHED_PORT` |
| 400 `image_too_large` for legitimate sizes | Pixel budget too low | Raise `BARCODE_MAX_IMAGE_PIXELS` |
| 400 `dimensions_too_small` | Requested `width` or `height` cannot hold the symbol | Use the minimum stated in the message, `text=false`, or a smaller explicit `scale` |
| Images render but will not scan | Scaled up/down by the consumer, quiet zone cropped, PDF417 at `scale=1` | Request a larger `scale`; keep aspect ratio; do not crop |
| Browser `fetch()` blocked by CORS | Origin not allowed | Set `BARCODE_CORS_ORIGINS` |
| Docs 404 | `BARCODE_DOCS_ENABLED=false` | Enable, or use `documentation/api-reference.md` |

## Network trust boundary

The service has **no authentication or rate limiting** of its own. It is
intended to run on an internal network reachable by the web servers, report
servers and users that need barcode images. Because it is read-only and
bounded (input length, scale, height, pixel budget, CPU/memory limits), the
main risk from an untrusted caller is CPU consumption. If it must be reachable
from untrusted networks, place it behind a reverse proxy that provides TLS,
authentication and rate limiting; do not rely on obscurity of the URL.
