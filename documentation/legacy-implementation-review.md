# Legacy Implementation Review

Review of the experimental barcode service preserved under `IMPORT/`.
Performed as Phase 1 of task BS-001 on 2026-12-21. `IMPORT/` is read-only
reference material and was not modified.

## 1. Existing Architecture

Two independent experimental implementations exist.

### 1.1 `IMPORT/services/barcode.service/` ("Barcode Platform")

| Aspect | Finding |
|---|---|
| Language / runtime | Python 3.13 (virtualenv created from an Anaconda base) |
| Framework | FastAPI 0.138 + Starlette 1.3 |
| Entry point | `api/main.py` (`app = FastAPI(...)`); no `__main__`, no server launch command recorded |
| Dependency management | `requirements.txt` with `~=` ranges; no lock file. Celery is imported but not listed |
| Configuration | None. Redis host/port, cache TTL and sizes are hard-coded |
| HTTP routes | `GET /` (static dashboard), `GET /static/*`, `GET /health`, `GET /generate`, `POST /generate_async`, `POST /cache/flush`, `GET /cache/stats` |
| Barcode libraries | `python-barcode` (Code 128, EAN-13), `qrcode`, `pylibdmtx` (Data Matrix), `pdf417gen` (PDF417) |
| Image handling | All generation in memory (`BytesIO`); PNG returned via `StreamingResponse` |
| Caching | `cachetools.TTLCache` (1000 entries / 1 h) or Redis when reachable; MD5 of `data:type` as key |
| Async | Celery worker scaffolding in `workers/`; falls back to inline execution when Redis is absent |
| Logging | `logging.basicConfig` at INFO; request/response middleware class defined in `middleware.py` but never registered on the app |
| Error handling | `generate()` logs and re-raises; no exception handlers, so invalid input produces HTTP 500 with a stack trace |
| Tests / docs | None |
| Deployment | `docker.compose.txt` referencing a `Dockerfile` that does not exist; compose defines `api`, `worker` and `redis` services |
| UI | `ui/index.html`, `app.js`, `styles.css`: a dashboard that polls `/health` and renders `/generate` results |

### 1.2 `IMPORT/services/barcodes/barcode_api.py` ("Barcode + QR + GS1 API")

A single-file FastAPI application, apparently an earlier iteration.

| Aspect | Finding |
|---|---|
| Routes | `GET /generate`, `GET /types` |
| Formats | Everything in `barcode.PROVIDED_BARCODES` plus `qr` and `gs1` |
| Validation | Regex checks for EAN-13, EAN-8, UPC, Code 39 and GS1 bracket notation; wrapped in `HTTPException(400, ...)` |
| Options | `width` (100-2000) and `height` (50-1000) mapped to `module_width`/`module_height`; `output_format=base64` returns JSON |
| Caching | Unbounded module-level `dict` |
| `barcode_types.py` | Prints `barcode.PROVIDED_BARCODES`; a scratch script |

## 2. Functional Inventory

### 2.1 Supported symbologies (as actually implemented)

| Symbology | `barcode.service` | `barcodes/barcode_api.py` | Notes |
|---|---|---|---|
| Code 128 | Yes (default and silent fallback) | Yes | |
| EAN-13 | Yes, 12 or 13 digits | Yes | Checksum of 13-digit input is **not** verified; python-barcode silently recomputes it |
| EAN-8, UPC-A, Code 39, ITF, ISBN, ISSN, JAN, PZN, Codabar | No | Yes, via `PROVIDED_BARCODES` | Only EAN-8/UPC/Code 39 have validation |
| GS1-128 | Partial: AIs 01, 10, 17, 21 only; FNC1 prefix only (no separators between variable-length AIs) | Regex-only, FNC1 prefix only | Neither verifies GTIN check digits. Note python-barcode's own `"gs1"` key maps to ISBN-13, not GS1-128 |
| QR Code | Yes | Yes (box 10, border 2) | |
| Data Matrix | Yes via `pylibdmtx` | No | Requires the native `libdmtx` shared library; **broken on Python 3.12+** because the wrapper imports `distutils` |
| PDF417 | Yes via `pdf417gen` | No | Fails on values shorter than ~11 characters with the default 6 columns ("Minimum is 3 rows") |

### 2.2 Request / response contract

`GET /generate?data=<value>&type=<format>` (`barcode.service`) and
`GET /generate?data=<value>&barcode_type=<format>&width=&height=&output_format=`
(`barcode_api.py`). Both return `image/png` bodies with HTTP 200; `barcode_api.py`
can also return `{"image": "<base64>"}`.

Both are directly usable as `<img src>` targets. Neither sets `Cache-Control`,
`Content-Disposition` or supports `HEAD`.

### 2.3 Rendering parameters

- `barcode.service`: none; python-barcode `ImageWriter` defaults (millimetre
  based, 300 dpi, text always drawn).
- `barcode_api.py`: `width`/`height` approximations. `module_width = width/1000`
  mm is far below python-barcode's enforced minimum for Code 128, so the
  parameter had little practical effect.

### 2.4 Error behaviour

- `barcode.service`: unknown `type` silently renders Code 128; any
  `ValueError` becomes an unhandled HTTP 500.
- `barcode_api.py`: validated cases return 400; everything else is re-raised as
  `HTTPException(500, str(e))`, leaking library error text.

## 3. Reusable Components

| Component | Decision |
|---|---|
| FastAPI + Uvicorn stack | **Retained** - well suited, already proven by the experiment |
| `python-barcode`, `qrcode`, `pdf417gen` | **Retained** (pinned, current releases) |
| `pylibdmtx` | **Replaced** by `ppf-datamatrix` (pure Python, no native library, works on Python 3.13) |
| EAN/UPC/Code 39 regex validation idea | **Retained and extended** (check-digit verification added) |
| GS1 bracket notation + AI table | **Retained and extended** (60+ AIs, FNC1 separators, check digits) |
| `/generate`, `/types`, `output_format=base64` contract | **Retained** as a compatibility layer |
| Request-ID middleware concept | **Retained** (reimplemented as pure ASGI middleware, actually registered) |
| In-memory generation / `BytesIO` | **Retained** |
| Redis / Celery / cache endpoints / dashboard UI | **Dropped** - see Section 4 and 6 |

## 4. Known Limitations

1. No tests, no README, no deployment that works (`Dockerfile` missing).
2. Celery module references `celery_app` (undefined name; the variable is
   `celeryapp`) - the async path cannot have been exercised.
3. `LoggingMiddleware` is defined but never added to the application.
4. `router = APIRouter()` is declared twice.
5. Caching by MD5 of the input gives no measurable benefit for sub-10 ms
   renders and adds a Redis dependency plus unbounded memory in
   `barcode_api.py`.
6. Unknown formats fall back to Code 128 silently, hiding client bugs.
7. No bounds on input length or image size.
8. Data Matrix depends on a native library and a removed standard-library
   module.
9. PDF417 fails for short values.
10. Human-readable text is always rendered and cannot be disabled.
11. Python-barcode's `ImageWriter` sizes bars in millimetres; at small sizes
    module widths become non-integer pixel counts which degrades scan
    reliability.

## 5. Identified Security Concerns

| Concern | Detail |
|---|---|
| Unbounded resource use | No limit on `data` length or image dimensions; a long Code 128 value at a large size can allocate very large bitmaps |
| Information disclosure | Stack traces / library messages returned to callers on failure |
| Unauthenticated mutating endpoints | `POST /cache/flush` is open to anyone |
| Hard-coded infrastructure addresses | `localhost:6379` for Redis in three places |
| Credentials | None found in source or configuration (verified by inspection) |
| Dependency hygiene | `~=` ranges without a lock; `fastapi~=0.138` and `starlette~=1.3` are inconsistent pins |
| Filesystem | No writes; static UI files are read from disk (acceptable) |

## 6. Recommended Implementation Approach (adopted)

1. Keep Python / FastAPI / Uvicorn; package the service as `barcode_service`
   under `src/` with a clear split between HTTP, validation, encoding and
   rasterisation.
2. Use the barcode libraries only to compute module patterns and check
   digits; rasterise in Pillow with exact integer pixels per module so that
   every output is scanner-friendly and dimensions are predictable.
3. Expose `GET /barcode?value=&format=&scale=&height=&text=` as the primary
   route; keep `GET /generate` and `GET /types` for compatibility.
4. Return a consistent JSON error contract with HTTP 400 for all client
   errors; mask server errors.
5. Enforce configurable limits on value length, scale, height and total pixel
   budget.
6. Drop Redis, Celery, cache endpoints and the dashboard. The service is
   stateless; HTTP `Cache-Control` headers let browsers, proxies and
   reporting tools cache instead.
7. Replace `pylibdmtx` with `ppf-datamatrix`.
8. Provide `/health` and `/ready`, structured logging, non-root Docker image,
   Compose file, tests with real decode verification (zxing-cpp).

## 7. Compatibility Considerations

| Legacy behaviour | New behaviour | Impact |
|---|---|---|
| `GET /generate?data=&type=` -> PNG | Unchanged | None |
| `GET /generate?data=&barcode_type=` | Unchanged | None |
| `output_format=base64` -> `{"image": ...}` | Same key, plus `media_type`, `width`, `height`, `format` | Additive |
| `width`/`height` on `/generate` | `width` is mapped to `scale = round(width/100)`; `height` is the bar height in pixels | Images are similar in size but not pixel-identical |
| Unknown `type` -> Code 128 | HTTP 400 `unsupported_format` | **Breaking by design**; documented |
| Invalid value -> HTTP 500 | HTTP 400 with JSON error | Improvement |
| `type=gs1` | Alias of `gs1-128`; now requires valid AIs and check digits | Stricter |
| `/types` | Returns all format names and aliases | Superset |
| `/health` returned Redis/Celery status | Returns `{"status":"ok", ...}`; `/ready` added | Shape changed |
| `POST /generate_async`, `/cache/*`, `/`, `/static` | Removed (`/` now returns a JSON service descriptor) | Removed experimental features |
| Legacy `ean13` with wrong 13th digit silently corrected | Rejected with HTTP 400 | Stricter |

## 8. Unresolved Questions

1. Which reporting product(s) consume the images? Compatibility has been
   verified with browsers and generic HTTP clients only; no specific reporting
   tool was tested.
2. Is any consumer relying on the Code 128 silent fallback for unknown types?
3. Should the dashboard UI be reintroduced as a separate static site? It was
   intentionally left out of the service per the task's scope guidance.
4. Is PDF417 with `scale=1` ever required? It renders but is below the size
   the reference decoder can read; `scale>=2` is recommended.
