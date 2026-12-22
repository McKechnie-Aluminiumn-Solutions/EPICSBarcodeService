# Architecture

## Overview

The EPICS Barcode Service is a stateless HTTP service that turns a query
string into a PNG barcode image. Every request is handled entirely in memory
and independently of every other request; there is no database, cache store,
queue or filesystem state. This keeps the service trivially horizontally
scalable and safe to restart at any time. The only in-process state is the
read-only diagnostics collector (request counters and a bounded recent
history), which is observability data, not application state.

```
Client (browser <img>, report engine, curl)        Operator browser
        |                                                 |
        |  GET /barcode?value=...&format=...              |  GET /diagnostics, /api/diagnostics/*
        v                                                 v
+--------------------------------------------------------------+
| Uvicorn (ASGI server, PID 1 in the container)                |
|  +--------------------------------------------------------+  |
|  | FastAPI application (barcode_service.app.create_app)   |  |
|  |                                                        |  |
|  |  RequestContextMiddleware  - caller id, request id,    |  |
|  |                              access log, diagnostics   |  |
|  |  CORSMiddleware (optional) - BARCODE_CORS_ORIGINS      |  |
|  |                                                        |  |
|  |  api/routes.py      /barcode /generate /formats /types |  |
|  |  api/health.py      /health /ready                     |  |
|  |  api/diagnostics.py /api/diagnostics/* /diagnostics    |  |
|  |  errors.py          exception handlers -> JSON errors  |  |
|  |         |                        |                     |  |
|  |         v                        v                     |  |
|  |  barcodes/service.py      diagnostics/collector.py     |  |
|  |     registry.py  -> FormatSpec (name, aliases, rules)  |  |
|  |     validation.py-> symbology value rules, check digits|  |
|  |     gs1.py       -> GS1 AI parsing / FNC1 payload      |  |
|  |     linear.py    -> python-barcode patterns + Pillow   |  |
|  |     matrix.py    -> qrcode / ppf-datamatrix / pdf417gen|  |
|  |                     + Pillow                           |  |
|  +--------------------------------------------------------+  |
+--------------------------------------------------------------+
```

## Technology stack

| Layer | Choice | Reason |
|---|---|---|
| Language | Python 3.12+ (3.13 in the image) | Retained from the experimental implementation |
| Web framework | FastAPI | Retained; gives validation, OpenAPI and ASGI for free |
| ASGI server | Uvicorn (`uvicorn[standard]`) | Production-grade, graceful shutdown, proxy header support |
| Linear encoding | `python-barcode` | Mature pattern/check-digit implementation for Code 128/39, EAN, UPC, ITF, GS1-128 |
| QR Code | `qrcode` | Pure Python, standard choice |
| Data Matrix | `ppf-datamatrix` | Pure Python; replaces `pylibdmtx`, which needs a native library and no longer imports on Python 3.12+ |
| PDF417 | `pdf417gen` | Pure Python |
| Rasterisation | Pillow | Shared by all symbologies; integer pixel geometry |
| Tests | pytest, `fastapi.testclient`, `zxing-cpp` | zxing-cpp decodes generated images to prove they are scannable |

No native barcode libraries are required; the Docker image is
`python:3.13-slim` plus wheels.

## Source layout

```
src/barcode_service/
  __init__.py          version
  __main__.py          `python -m barcode_service` -> uvicorn
  app.py               create_app(): wiring, lifespan self-test, root descriptor
  config.py            Settings dataclass, BARCODE_* env parsing, validation
  logging_config.py    text/JSON formatters, request-id context variable
  middleware.py        RequestContextMiddleware (pure ASGI): caller identity,
                       request id, access log, diagnostics accounting
  errors.py            BarcodeError hierarchy + exception handlers
  healthcheck.py       stdlib-only probe for Docker HEALTHCHECK
  api/
    routes.py          /barcode, /generate, /formats, /types
    health.py          /health, /ready
    diagnostics.py     /api/diagnostics/*, /diagnostics page, /static assets, access guard
    schemas.py         Pydantic response models (OpenAPI)
  barcodes/
    models.py          RenderOptions, EncodedSymbol, BarcodeImage
    registry.py        FORMATS table and alias resolution
    validation.py      per-symbology validators
    gs1.py             GS1 AI table, parser, check digit, FNC1 payload
    linear.py          1D encoders + rasteriser
    matrix.py          2D encoders + rasteriser
    service.py         generate_barcode() pipeline and limits
  diagnostics/
    collector.py       DiagnosticsCollector: counters, recent deque, load buckets
  dashboard/
    index.html, diagnostics.css, diagnostics.js   read-only dashboard (no build step)
```

## Request processing

1. **Middleware** resolves the caller (TCP peer, or the right-most untrusted
   `X-Forwarded-For` address when the peer is a trusted proxy), assigns or
   validates an `X-Request-ID`, stores both in a `ContextVar`/the ASGI scope
   state, and - after the response has completed - records the request in
   the diagnostics collector (workload paths only) and emits one access-log
   line with method, path, status, duration and client.
2. **FastAPI** parses and type-checks query parameters. Type failures are
   converted by `errors.py` into the standard JSON error contract with HTTP
   400 (`missing_parameter` / `invalid_parameter`).
3. **Route handler** calls `generate_barcode()` and wraps the returned bytes in
   a `Response` with `image/png`, cache and dimension headers.
4. **Exception handlers** map `BarcodeError` subclasses to HTTP 400 with a
   machine-readable code, `HTTPException` to 403/404/405, and anything else to
   a masked HTTP 500 that is logged with a stack trace. The error code is
   placed on the scope state so the diagnostics record carries it.

## Diagnostics (`diagnostics/collector.py`, `api/diagnostics.py`)

Observability only; no endpoint mutates anything.

- **Instrumentation point**: the `finally` block of `RequestContextMiddleware`,
  so every request is counted exactly once at completion with its final
  status, including unhandled exceptions (recorded as 500 with
  `error=internal_error` before the outer server-error handler runs).
- **Scope**: `is_workload_path()` excludes `/health`, `/ready`, `/docs*`,
  `/redoc`, `/openapi.json`, `/diagnostics`, `/static/*` and
  `/api/diagnostics/*` from counters, transactions and load buckets alike, so
  the dashboard cannot inflate its own numbers.
- **Data kept per transaction**: completion timestamp (UTC), method, path
  (never the query string), status, success flag (`status < 400`), duration,
  caller (`id` + `source`), request id and a small `detail` dict copied from
  response headers (format, width, height) or the error code. No payloads,
  bodies, headers or credentials.
- **Retention**: a `collections.deque(maxlen=BARCODE_DIAGNOSTICS_HISTORY_LIMIT)`
  (10-10,000, default 100), newest first. Lifetime counters are plain
  integers. Load is a dict of 5-minute UTC-aligned buckets pruned to the last
  24 hours on each record; the recent-rate window is a dict of per-second
  counts pruned to 60 s. Memory is therefore bounded regardless of traffic.
- **Concurrency**: a single `threading.Lock` guards all mutations and
  snapshot reads; the critical sections are O(buckets) at most, so reads do
  not materially block request handling. Uptime uses `time.monotonic()`.
- **Process-local**: everything lives in the worker process; restart resets
  it and multiple Uvicorn workers do not share state (`process_id` and
  `scope: "process-local"` are reported in the summary).
- **Access**: `BARCODE_DIAGNOSTICS_ENABLED` registers/unregisters the routes;
  `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` is enforced by a FastAPI dependency
  on every diagnostics route using the resolved caller address.
- **Dashboard**: three static files served from the package by explicit
  routes (no `StaticFiles` mount, no build tooling, no chart library). The
  page polls the three JSON endpoints; the poller runs one request at a time
  and schedules the next tick only after the previous one completes, so a
  slow server never causes overlapping polls.

## Client identity and forwarded headers

Uvicorn's own proxy-header handling is disabled (`proxy_headers=False`).
`RequestContextMiddleware` treats the TCP peer as authoritative and consults
`X-Forwarded-For`/`X-Forwarded-Proto` only when the peer is inside
`BARCODE_TRUSTED_PROXIES` (default `127.0.0.1`). The client is the right-most
forwarded address that is not itself a trusted proxy; malformed chains yield
`unknown`. `X-Forwarded-Proto` from a trusted proxy updates the request
scheme so documentation URLs are generated correctly behind TLS termination.

## Barcode generation flow (`barcodes/service.py`)

```
resolve_format(name)      -> FormatSpec or UnsupportedFormatError
length guard              -> ValueTooLongError (BARCODE_MAX_VALUE_LENGTH)
resolve_options()         -> RenderOptions or InvalidOptionError (scale/width/height bounds);
                             linear gets default_height, matrix keeps height=None
spec.validator(value)     -> normalised value or InvalidValueError (rules, check digits)
spec.encoder(value)       -> EncodedSymbol (module pattern) or InvalidValueError
_fit()                    -> chooses the scale for the requested width/height (auto scale =
                             largest that fits every requested dimension, never below the
                             format's min_auto_scale) or DimensionsTooSmallError naming the
                             failing parameter and its minimum
compute exact dimensions  -> ImageTooLargeError before any allocation
render (linear | matrix)  -> PIL.Image of exactly the requested width/height, symbol centred
pixel budget re-check     -> ImageTooLargeError
PNG encode                -> BarcodeImage(bytes, media_type, width, height, format)
```

Key design points:

- **Encoders only produce module patterns.** `python-barcode` is used for its
  `build()` output (a `'1'/'0'` string) and check-digit logic, not its
  millimetre-based `ImageWriter`. The 2D libraries likewise return module
  grids. All rasterisation happens in `linear.py` / `matrix.py` with an exact
  integer number of pixels per module, which maximises scan reliability and
  makes output width predictable (`(modules + quiet zones) x scale`).
- **Exact-size canvas (BS-003 height, BS-003.A width).** Any requested
  `width`/`height` is the delivered image size. Linear: the canvas is
  `height` tall; top/bottom margins (`max(2, scale)`) and the text line are
  reserved first and the bars fill the remainder, which must be at least
  `MIN_BAR_HEIGHT` (10 px); the symbol with its quiet zones is centred in
  `width`. Matrix: the symbol is rendered at an integer scale and centred on
  the canvas - square when only one dimension is given for QR/Data Matrix,
  natural otherwise. Scale selection (`service._fit`): explicit `scale` is
  honoured or the request rejected; otherwise the largest scale that fits
  every requested dimension is used (linear: only when `width` is requested;
  matrix: whenever a dimension is requested), bounded below by the format's
  `min_auto_scale` (PDF417: 2). Extra space is always white margin; symbols
  are never resampled, cropped or stretched.
- **Human-readable text** is drawn with the DejaVu Sans Mono font bundled with
  python-barcode, sized from `scale` and shrunk (down to 7 px) to fit both
  the bar width and the height budget.
- **GS1-128** values are parsed from bracket notation into elements, each
  checked against an AI table (length, numeric/CSET 82, check digit). The
  Code 128 payload places FNC1 after variable-length elements that are not
  last; `python-barcode`'s `Gs1_128` class adds the leading FNC1.
- **Resource limits** are enforced twice: an estimate before rendering (so a
  hostile request cannot allocate a huge bitmap) and the actual size after.
- **Determinism**: identical parameters always produce identical bytes, which
  is why responses carry `Cache-Control: public, max-age=..., immutable`.

## Configuration

`config.Settings` is a frozen dataclass populated from `BARCODE_*` environment
variables by `load_settings()`. Every value is validated at startup; an
invalid value exits with code 2 and a message on stderr. The full list is in
the [deployment guide](deployment-guide.md#environment-variables).

The application factory receives a `Settings` instance (`create_app(settings)`),
so tests construct settings directly without touching the environment.

## Logging

One handler on the root logger writes to stdout in either text or JSON lines
(`BARCODE_LOG_FORMAT`). Uvicorn's own access log is disabled and replaced by
the middleware's single structured line per request. Docker captures stdout,
so `docker logs` / `docker compose logs` show everything.

## Concurrency model

Route handlers are plain `def` functions, so FastAPI runs them on the
threadpool; rendering is CPU-bound and takes single-digit milliseconds. The
service holds no shared mutable state apart from a small `lru_cache` of
loaded fonts, so concurrent requests cannot interfere. `BARCODE_WORKERS` can
start several Uvicorn worker processes when a single core is insufficient.

## Runtime dependencies

Pinned in `requirements.txt` (used for the Docker image) and expressed as
compatible ranges in `pyproject.toml` (used for local installs). Development
and test dependencies are in `requirements-dev.txt` / the `dev` extra.

## Design decisions and trade-offs

| Decision | Rationale |
|---|---|
| Stateless, no cache | Render cost (~2-10 ms) is lower than a network cache round trip; HTTP caching headers let clients cache instead. Removes Redis. |
| No async job queue | Generation is synchronous and fast; Celery added failure modes without benefit. |
| No dashboard UI | Out of scope for an image service; `/docs` provides interactive exploration. |
| Reject unknown formats | Silent Code 128 fallback hid client bugs. |
| Verify supplied check digits | Prevents printing a barcode that differs from what the caller believes it encodes. |
| `scale` instead of `width` | A pixel-per-module parameter gives exact, scanner-friendly output; `width` is still accepted on the legacy route as a hint. |
| Custom rasteriser | Avoids fractional module widths at small sizes and unifies 1D/2D rendering. |
| Pure-Python Data Matrix | Removes a native dependency and a Python 3.12+ incompatibility. |
