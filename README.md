# EPICS Barcode Service

A small, stateless HTTP service that renders barcode images on demand.
Request a URL, get a PNG:

```
GET /barcode?value=EPICS-0001&format=code128   ->   image/png
```

Designed to be embedded directly in HTML `<img>` tags, report designers and
any HTTP client, with no barcode library or font on the consumer side.

## Overview

The service replaces an experimental prototype (preserved read-only under
[`IMPORT/`](IMPORT/)) with a maintainable, tested, containerised
implementation. It keeps the prototype's Python/FastAPI foundation and its
`/generate` URL contract, adds proper validation, consistent errors, resource
limits, health probes, structured logging and a hardened Docker deployment,
and drops the experimental Redis cache, Celery queue and dashboard.

Generation is synchronous and in-memory (typically 2-10 ms). Output is
deterministic, so responses carry HTTP caching headers instead of the service
maintaining a cache.

## Supported barcode formats

| Format | Name | Value rules |
|---|---|---|
| Code 128 | `code128` | Printable ASCII |
| Code 39 | `code39` | `A-Z 0-9 space - . $ / + %` |
| EAN-13 | `ean13` | 12 digits (check digit computed) or 13 (verified) |
| EAN-8 | `ean8` | 7 or 8 digits |
| UPC-A | `upca` | 11 or 12 digits |
| Interleaved 2 of 5 | `itf` | Even number of digits |
| GS1-128 | `gs1-128` | `(01)09501101530003(17)261231(10)LOT42` - AI rules and check digits verified |
| QR Code | `qr` | Any text (UTF-8) |
| Data Matrix | `datamatrix` | ASCII text |
| PDF417 | `pdf417` | Any text (UTF-8) |

Aliases such as `qrcode`, `upc`, `gs1`, `ean` are accepted; `GET /formats`
lists everything with its rules. Every format is covered by tests that decode
the generated image with an independent reader (zxing-cpp) and compare it
with the input.

## Key features

- Single-URL integration; `GET` and `HEAD`; `Cache-Control: public, immutable`.
- Precise rendering: every module is an exact integer number of pixels
  (`scale`); `width` and `height` are the **exact pixel size of the delivered
  image** for every format (give one, both or neither); optional
  human-readable `text`.
- Strict validation with clear, machine-readable JSON errors (HTTP 400).
- Check-digit verification for EAN/UPC/GTIN/SSCC; GS1 application identifier
  table with automatic FNC1 separators.
- Limits on value length, scale, height and total pixels; masked 500s.
- `/health` and `/ready` probes; request-id correlation; text or JSON logs.
- Read-only diagnostics dashboard (`/diagnostics`) and JSON API: uptime,
  counters, servicing rate, 24-hour load graph, recent sanitized transactions.
- OpenAPI docs at `/docs`.
- Legacy-compatible `/generate` and `/types` routes.
- Non-root, read-only, multi-stage Docker image with health check and Compose file.

## Technology stack

Python 3.12+ · FastAPI · Uvicorn · python-barcode · qrcode · ppf-datamatrix ·
pdf417gen · Pillow · pytest · zxing-cpp (tests only) · Docker / Compose.
No native barcode libraries are required.

## Repository structure

```
.
├── src/barcode_service/      application package (see documentation/architecture.md)
│   ├── api/                  HTTP routes, health, diagnostics API, schemas
│   ├── barcodes/             validation, GS1, encoders, rasterisers, registry
│   ├── diagnostics/          in-memory request accounting (collector)
│   └── dashboard/            read-only diagnostics page (HTML/CSS/JS, no build step)
├── tests/                    unit, api, docker (pytest) and dashboard (node --test) suites
├── documentation/            architecture, API, user, integration, deployment, management, legacy review
├── prompts/                  development prompts and their .response.md records (flat)
├── skills/                   project-specific agent skills
├── IMPORT/                   original experimental implementation (read-only reference)
├── Dockerfile, compose.yaml, .dockerignore, .env.example
├── pyproject.toml, requirements.txt, requirements-dev.txt
├── AGENTS.md                 instructions for coding agents
└── README.md
```

## Prerequisites

- **Docker route**: Docker Engine with Compose v2.
- **Local route**: Python 3.12 or newer and `pip`. Validated with Python 3.13.
  Node.js 18+ is only needed to run the dashboard logic tests.

## Local installation

```bash
python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1
# Linux/macOS:         source .venv/bin/activate
pip install -r requirements-dev.txt     # runtime pins + pytest/httpx2/zxing-cpp
pip install -e .                        # the service itself, editable
```

Runtime only: `pip install -r requirements.txt && pip install --no-deps .`

## Local development

```bash
python -m barcode_service                    # http://localhost:8000
# or with auto-reload:
uvicorn barcode_service.app:create_app --factory --reload --port 8000
```

Then open <http://localhost:8000/docs> or:

```bash
curl -o code.png "http://localhost:8000/barcode?value=EPICS-0001&format=code128"
```

## Configuration

Everything is configured with `BARCODE_*` environment variables (all
optional). The most relevant:

| Variable | Default | Purpose |
|---|---|---|
| `BARCODE_PORT` | `8000` | Listen port |
| `BARCODE_LOG_FORMAT` | `text` (`json` in Docker) | Log format |
| `BARCODE_LOG_LEVEL` | `INFO` | Log level |
| `BARCODE_DOCS_ENABLED` | `true` | Serve `/docs` and `/openapi.json` |
| `BARCODE_CORS_ORIGINS` | empty | Allowed browser origins for `fetch()` |
| `BARCODE_MAX_VALUE_LENGTH` | `1024` | Max characters in `value` |
| `BARCODE_MAX_SCALE` / `BARCODE_MAX_HEIGHT` / `BARCODE_MAX_WIDTH` | `20` / `1000` / `10000` | Rendering bounds |
| `BARCODE_MAX_IMAGE_PIXELS` | `25000000` | Max image area |
| `BARCODE_CACHE_MAX_AGE` | `3600` | `Cache-Control` max-age (0 = `no-store`) |
| `BARCODE_TRUSTED_PROXIES` | `127.0.0.1` | Proxies whose `X-Forwarded-*` headers are trusted |
| `BARCODE_DIAGNOSTICS_ENABLED` | `true` | Serve `/diagnostics` and `/api/diagnostics/*` |
| `BARCODE_DIAGNOSTICS_HISTORY_LIMIT` | `100` | Recent transactions kept (10-10000) |
| `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` | empty | Client networks allowed to read diagnostics (empty = any) |

Full list: [documentation/deployment-guide.md](documentation/deployment-guide.md#environment-variables).
Invalid values stop startup with exit code 2 and an explanatory message.

## API usage examples

```bash
# Code 128 with defaults (scale 3, image exactly 100 px tall, text shown)
curl -o a.png "http://localhost:8000/barcode?value=EPICS-0001"

# EAN-13 from 12 digits (check digit computed), exactly 150 px tall
curl -o b.png "http://localhost:8000/barcode?value=590123412345&format=ean13&scale=4&height=150"

# Exact 300 x 50 px image for a fixed layout slot (bars auto-sized, centred)
curl -o w.png "http://localhost:8000/barcode?value=123456789&format=code128&width=300&height=50"

# GS1-128 with GTIN, expiry and lot
curl -o c.png "http://localhost:8000/barcode?value=(01)09501101530003(17)261231(10)LOT42&format=gs1-128"

# QR code (URL-encoded value), exactly 120 x 120 px
curl -o d.png "http://localhost:8000/barcode?value=https%3A%2F%2Fexample.com&format=qr&height=120"

# Bars only
curl -o e.png "http://localhost:8000/barcode?value=NO-TEXT&format=code39&text=false"

# Legacy route (unchanged URL shape from the prototype)
curl -o f.png "http://localhost:8000/generate?data=EPICS-0001&type=code128"
curl "http://localhost:8000/generate?data=EPICS-0001&type=qr&output_format=base64"

# Discover formats / errors
curl http://localhost:8000/formats
curl "http://localhost:8000/barcode?value=12&format=ean13"
# {"error":{"code":"invalid_value","message":"EAN-13 requires 12 digits ...","param":"value"},"request_id":"..."}
```

HTML:

```html
<img src="http://localhost:8000/barcode?value=EPICS-0001&format=code128&width=300&height=60" alt="EPICS-0001" width="300" height="60">
```

See [documentation/api-reference.md](documentation/api-reference.md) for the
complete parameter and error reference.

## Docker build

```bash
docker build -t epics-barcode-service:1.0.0 .
docker run --rm -p 8000:8000 epics-barcode-service:1.0.0
```

The image runs as uid 10001, has a built-in `HEALTHCHECK`, logs JSON to
stdout and stops gracefully on `SIGTERM`.

## Docker Compose deployment

```bash
cp .env.example .env            # optional
docker compose up -d --build
docker compose ps               # ... Up (healthy)  0.0.0.0:8099->8000/tcp
curl -fsS http://localhost:8099/health
docker compose logs -f
docker compose down
```

Compose publishes the service on host port **8099** (container port 8000).
Change it with `BARCODE_PUBLISHED_PORT=9000 docker compose up -d`.
Details: [documentation/deployment-guide.md](documentation/deployment-guide.md).

## Health checks

| Endpoint | Purpose | Healthy |
|---|---|---|
| `GET /health` | Liveness | `200 {"status":"ok","service":"epics-barcode-service","version":"1.0.0"}` |
| `GET /ready` | Readiness (render self-test) | `200 {"status":"ready","checks":{"render_code128":"ok","render_qr":"ok"}}` |

Docker: `docker inspect --format '{{.State.Health.Status}}' epics-barcode-service`.

## Diagnostics dashboard

A **read-only** diagnostics screen is served at `/diagnostics`
(`http://localhost:8099/diagnostics` for the Compose deployment). It shows
uptime, total/successful/failed workload requests, the servicing rate (last
60 s), a rolling 24-hour load graph in 5-minute buckets, and the latest
transactions (sanitized: method + path, caller IP, status, duration, format
or error code - never barcode values). Auto-refresh is selectable between
30 s / 1 min / 5 min / 10 min (default 1 min). The same data is available as
JSON from `/api/diagnostics/summary`, `/api/diagnostics/transactions` and
`/api/diagnostics/load`.

Figures are per process and in memory (reset on restart). Health probes,
docs and the dashboard itself are excluded from the counts. Access can be
limited with `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` or the feature disabled
with `BARCODE_DIAGNOSTICS_ENABLED=false`; see the
[deployment guide](documentation/deployment-guide.md#diagnostics-access).

## Testing

```bash
pytest                                   # unit + API tests (Docker tests auto-skip)
pytest tests/unit                        # generation, GS1, dimensions, diagnostics collector, configuration
pytest tests/api                         # HTTP contract, errors, legacy routes, diagnostics API, concurrency
BARCODE_DOCKER_TESTS=1 pytest -m docker  # build image, run container, probe health, decode a barcode
node --test tests/dashboard              # dashboard polling/formatting/chart logic (Node 18+)
```

PowerShell: `$env:BARCODE_DOCKER_TESTS="1"; pytest -m docker`.

Image tests verify PNG validity *and* decode the image with zxing-cpp to
confirm it contains the expected value. Results from the initialization run
are recorded in
[prompts/BS-001-Project-Initialization.response.md](prompts/BS-001-Project-Initialization.response.md).

## Troubleshooting

| Problem | Resolution |
|---|---|
| `Configuration error: ...` at startup | Fix the named `BARCODE_*` variable |
| 400 `unsupported_format` | Use a name from `GET /formats` (the prototype silently fell back to Code 128; this service does not) |
| 400 `invalid_value` check digit | Supply the number without its check digit, or correct it |
| 400 `image_too_large` | Reduce `scale`/`height`, or raise `BARCODE_MAX_IMAGE_PIXELS` |
| 400 `dimensions_too_small` | `width`/`height` cannot hold the barcode; use the minimum given in the message, `text=false`, or a smaller `scale` |
| Image does not scan | Do not upscale/crop the image; use `scale>=2` for PDF417 |
| Port already in use | `BARCODE_PORT` (local) or `BARCODE_PUBLISHED_PORT` (Compose) |
| Browser `fetch()` CORS error | Set `BARCODE_CORS_ORIGINS` (plain `<img>` needs nothing) |

More: [deployment guide troubleshooting](documentation/deployment-guide.md#troubleshooting),
[management guide](documentation/management-guide.md#operational-troubleshooting).

## Documentation

| Document | Content |
|---|---|
| [architecture.md](documentation/architecture.md) | Components, request flow, design decisions |
| [api-reference.md](documentation/api-reference.md) | Endpoints, parameters, formats, errors |
| [user-guide.md](documentation/user-guide.md) | How to request and size barcodes, reading errors |
| [integration-guide.md](documentation/integration-guide.md) | HTML, backends, reporting tools, migration |
| [deployment-guide.md](documentation/deployment-guide.md) | Local/Docker/Compose deployment, variables, upgrade, rollback |
| [management-guide.md](documentation/management-guide.md) | Operations, logs, monitoring, security |
| [legacy-implementation-review.md](documentation/legacy-implementation-review.md) | Review of the `IMPORT/` prototype |
| [prompts/README.md](prompts/README.md) | Prompt/response conventions |
| [skills/README.md](skills/README.md) | Agent skills |
| [AGENTS.md](AGENTS.md) | Rules for coding agents |

## Limitations

- No authentication or rate limiting; intended for trusted networks or
  behind a proxy (see the trust-boundary note in the deployment guide).
- PNG output only (no SVG/JPEG).
- Black-on-white only; no colour or rotation parameters.
- GS1-128 supports a curated set of common application identifiers, not the
  full GS1 registry.
- Data Matrix accepts ASCII only; PDF417 at `scale=1` renders but is below
  reliable reader resolution for short values.
- No specific commercial reporting product has been validated; generic
  URL-image integration was tested with browsers and HTTP clients.

## Maintenance

- Dependencies: exact pins in `requirements.txt` / `requirements-dev.txt`
  (used by Docker and CI-style installs), ranges in `pyproject.toml`. Update
  pins, run `pytest` and the Docker tests, then rebuild the image.
- Version: bump `pyproject.toml` and `src/barcode_service/__init__.py`
  together.
- Adding a symbology: see `skills/barcode-development/SKILL.md` - add a
  validator, an encoder, a `FormatSpec` entry, tests with decode
  verification, and update the API reference and this README.
- Keep `IMPORT/` unchanged; it is historical reference only.
- Every agent-executed prompt must leave a `prompts/<name>.response.md`
  record (see `AGENTS.md`).

## License

Released into the public domain under the [Unlicense](LICENSE).
