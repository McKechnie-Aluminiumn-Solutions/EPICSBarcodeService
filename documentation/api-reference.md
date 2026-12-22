# API Reference

Base URL examples assume the service is reachable at `http://localhost:8000`.
An interactive OpenAPI document is served at `/docs` (Swagger UI), `/redoc`
and `/openapi.json` unless `BARCODE_DOCS_ENABLED=false`.

All endpoints are read-only (`GET`, plus `HEAD` on image routes). There is no
authentication; see the [deployment guide](deployment-guide.md#network-trust-boundary)
for the assumed trust boundary.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET, HEAD | `/barcode` | Generate a barcode image (primary route) |
| GET, HEAD | `/generate` | Generate a barcode image (legacy-compatible route) |
| GET | `/formats` | Describe supported formats, aliases and value rules |
| GET | `/types` | Flat list of accepted format identifiers (legacy route) |
| GET | `/health` | Liveness probe |
| GET | `/ready` | Readiness probe (runs a render self-test at startup) |
| GET | `/` | Service descriptor (version, formats, endpoint map) |
| GET | `/diagnostics` | Read-only diagnostics dashboard (HTML) |
| GET | `/api/diagnostics/summary`, `/api/diagnostics/transactions`, `/api/diagnostics/load` | Read-only diagnostics API (see [Diagnostics](#diagnostics-read-only)) |
| GET | `/docs`, `/redoc`, `/openapi.json` | API documentation (optional) |

---

## `GET /barcode`

Returns a PNG image.

### Query parameters

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| `value` | string | yes | - | Data to encode. Must be 1 to `BARCODE_MAX_VALUE_LENGTH` (default 1024) characters. URL-encode reserved characters. |
| `format` | string | no | `code128` | Format name or alias, case-insensitive. See [Supported formats](#supported-formats). |
| `scale` | integer | no | per format (3, or 8 for QR/Data Matrix) | Pixels per module: the narrow bar width for linear symbologies, the cell size for matrix symbologies. Range `BARCODE_MIN_SCALE`..`BARCODE_MAX_SCALE` (default 1..20). |
| `width` | integer | no | derived from data and `scale` | **Exact pixel width of the delivered image**, including quiet zones. Range 1..`BARCODE_MAX_WIDTH` (default 10000); must also be at least the symbol's minimum (see [Image geometry](#image-geometry)). |
| `height` | integer | no | linear: `BARCODE_DEFAULT_HEIGHT` (100); matrix: natural size | **Exact pixel height of the delivered image**, including margins, quiet zones and the text line. Range `BARCODE_MIN_HEIGHT`..`BARCODE_MAX_HEIGHT` (default 10..1000); must also be at least the symbol's minimum (see [Image geometry](#image-geometry)). |
| `text` | boolean | no | `true` | Draw the human-readable text under linear barcodes. Accepts `true/false`, `1/0`, `yes/no`, `on/off`. Ignored for matrix symbologies. |

### Successful response

- Status `200 OK`
- `Content-Type: image/png`
- Body: 8-bit greyscale (linear) or 1-bit (matrix) PNG, black on white.

Headers:

| Header | Example | Notes |
|---|---|---|
| `Content-Disposition` | `inline; filename="code128.png"` | Browsers display inline; "Save as" gets a sensible name |
| `Cache-Control` | `public, max-age=3600, immutable` | Output is deterministic for identical parameters. `no-store` when `BARCODE_CACHE_MAX_AGE=0` |
| `X-Barcode-Format` | `code128` | Canonical format name after alias resolution |
| `X-Image-Width`, `X-Image-Height` | `462`, `126` | Pixel dimensions |
| `X-Request-ID` | `3f9c...` | Correlation id (echoed from the request header when supplied) |

### Image geometry

All dimensions are device pixels; there is no DPI scaling. Output is always
rendered with an integer number of pixels per module - the service never
resamples a finished barcode to hit a size.

**Exact-size guarantee.** Any dimension you supply is delivered exactly:
`width` and/or `height` describe the final encoded PNG (`X-Image-Width` /
`X-Image-Height` echo them). The four combinations:

| Request | Width of the PNG | Height of the PNG |
|---|---|---|
| neither | derived: data x `scale` + quiet zones | linear 100 (`BARCODE_DEFAULT_HEIGHT`); matrix natural |
| `height` only | linear: derived; QR/Data Matrix: `= height` (square); PDF417: derived at the fitted scale | exactly `height` |
| `width` only | exactly `width` | linear 100; QR/Data Matrix: `= width` (square); PDF417: natural at the fitted scale |
| both | exactly `width` | exactly `height` |

If the symbol (with its quiet zones, and text when enabled) cannot fit the
requested size the service returns `400 dimensions_too_small` naming the
offending parameter - never a wrong-sized, cropped, resampled or stretched
image. Spare space is white margin (extra quiet zone) with the symbol
centred.

| Kind | Symbol width | Height layout |
|---|---|---|
| Linear (Code 128/39, EAN, UPC, ITF, GS1-128) | `(modules + 20) x scale` (10-module quiet zone each side), centred in `width` | margin, bars, optional text line, margin; the bars take whatever the margins and text do not |
| QR, Data Matrix (square) | `(modules + 2 x quiet) x scale`, centred | same, vertically centred |
| PDF417 | `(17 x columns + 1 + 4) x scale`, centred | `rows x 3 + 4` modules, vertically centred |

**Scale selection.** When `scale` is omitted and a dimension is requested the
service picks the largest integer scale (up to `BARCODE_MAX_SCALE`) whose
symbol fits *every* requested dimension - for linear symbologies this applies
when `width` is given (height alone keeps the default scale 3, since bar
height does not depend on module width); for matrix symbologies it applies
when either dimension is given. Automatic fitting never selects a scale below
the format's readable minimum (PDF417: 2). When `scale` is given explicitly
it is honoured and the symbol is centred, or the request is rejected if it
does not fit at that scale.

**Minimum sizes** (defaults, `scale=3` for linear unless automatic):

| Case | Minimum `width` | Minimum `height` |
|---|---|---|
| Linear, automatic scale | `modules + 20` (scale 1), e.g. 121 for `123456789` | - |
| Linear, `text=false` | `(modules + 20) x scale` | 2 x margin + 10 px bars = **16** at scale 3 (margin = max(2, scale)) |
| Linear, `text=true` | as above | 16 + smallest text line (7 px font) = **28** at scale 3 |
| QR | `(modules + 8) x scale` -> 29 for a version-1 symbol at scale 1 | same |
| Data Matrix | `(modules + 4) x scale` -> 14 for a 10x10 symbol at scale 1 | same |
| PDF417 | `(17 x columns + 5) x scale` -> 350 for 6 columns at automatic minimum scale 2 | `(rows x 3 + 4) x scale` -> 26 for 3 rows at scale 2 |

The error message always states the minimum for the current request.

Typical default outputs (no `width` or `height` supplied):

| Request | Size |
|---|---|
| `value=EPICS-0001&format=code128` | 462 x 100 |
| `value=590123412345&format=ean13` | 345 x 100 |
| `value=https://example.com&format=qr` | 264 x 264 |
| `value=EPICS-0001&format=datamatrix` | 144 x 144 |
| `value=EPICS-0001&format=pdf417` | 525 x 39 |

With `height`:

| Request | Size |
|---|---|
| `value=123456789&format=code128&height=50` | 363 x 50 |
| `value=https://example.com&format=qr&height=200` | 200 x 200 (auto scale 6, centred) |
| `value=EPICS-0001&format=pdf417&height=100` | 1225 x 100 (auto scale 7) |
| `value=EPICS-0001&format=pdf417&height=50` | 525 x 50 (scale 3, 39 px symbol centred) |

With `width` (and both):

| Request | Size |
|---|---|
| `value=123456789&format=code128&width=300` | 300 x 100 (auto scale 2 -> 242 px symbol centred) |
| `value=123456789&format=code128&width=600` | 600 x 100 (auto scale 4 -> 484 px symbol centred) |
| `value=123456789&format=code128&width=300&height=50` | 300 x 50 |
| `value=123456789&format=code128&width=400&scale=3` | 400 x 100 (363 px symbol, 18 px white each side) |
| `value=https://example.com&format=qr&width=300` | 300 x 300 (auto scale 9, centred) |
| `value=https://example.com&format=qr&width=600&height=200` | 600 x 200 (auto scale 6 -> 198 px symbol centred, not stretched) |
| `value=EPICS-0001&format=pdf417&width=350` | 350 x 26 (auto scale 2) |
| `value=123456789&format=code128&width=100` | `400 dimensions_too_small` - needs 121 px |
| `value=EPICS-0001&format=pdf417&width=300` | `400 dimensions_too_small` - needs 350 px at the readable minimum scale 2 |

**Output formats.** PNG (`image/png`) is the only output format. SVG is not
supported; if it is added later, the exact-size guarantee would apply to the
`width`/`height` attributes of the root element while the `viewBox` carries
the module grid - a renderer then decides the display size, so pixel
exactness cannot be promised for SVG the way it is for raster output.

### Examples

```bash
curl -o code.png "http://localhost:8000/barcode?value=EPICS-0001&format=code128"
curl -o ean.png  "http://localhost:8000/barcode?value=590123412345&format=ean13&scale=4&height=150"
curl -o qr.png   "http://localhost:8000/barcode?value=https%3A%2F%2Fexample.com&format=qr&scale=10"
curl -o gs1.png  "http://localhost:8000/barcode?value=(01)09501101530003(17)261231(10)LOT42&format=gs1-128"
curl -o bare.png "http://localhost:8000/barcode?value=NO-TEXT&format=code39&text=false"
curl -o w.png    "http://localhost:8000/barcode?value=123456789&format=code128&width=300&height=50"   # exactly 300x50
curl -o sq.png   "http://localhost:8000/barcode?value=https%3A%2F%2Fexample.com&format=qr&width=150"  # exactly 150x150
curl -I          "http://localhost:8000/barcode?value=PROBE"          # HEAD: headers only
```

---

## `GET /generate` (legacy-compatible)

Preserves the request shape of the experimental service so existing URLs keep
working.

| Parameter | Maps to | Notes |
|---|---|---|
| `data` (required) | `value` | |
| `type` | `format` | Legacy name used by `barcode.service` |
| `barcode_type` | `format` | Legacy name used by `barcode_api.py`; `type` wins if both are supplied |
| `width` | `scale` | `scale = max(1, round(width / 100))`, so the legacy default `width=300` gives `scale=3`. **Not** the final image width (that meaning is only available on `/barcode`); kept for compatibility with the prototype |
| `height` | `height` | Exact image height in pixels (same semantics as `/barcode`) |
| `output_format` | - | `image` (default) returns PNG; `base64` returns JSON |

`output_format=base64` response (`application/json`):

```json
{"image": "<base64 PNG>", "media_type": "image/png", "width": 462, "height": 100, "format": "code128"}
```

Behavioural difference from the experimental service: an unknown `type`
returns `400 unsupported_format` instead of silently rendering Code 128.

---

## `GET /formats`

```json
{
  "formats": [
    {
      "name": "ean13",
      "display_name": "EAN-13",
      "kind": "linear",
      "aliases": ["ean", "ean-13", "ean_13", "gtin13", "gtin-13"],
      "description": "International retail product barcode (GTIN-13).",
      "value_rules": "12 digits (check digit computed) or 13 digits (check digit verified).",
      "default_scale": 3,
      "supports_text": true
    }
  ]
}
```

## `GET /types`

```json
{"supported_types": ["code-128", "code-39", "code128", "..."]}
```

Sorted list of every accepted identifier (canonical names and aliases).

---

## Supported formats

| Canonical name | Aliases | Kind | Value rules |
|---|---|---|---|
| `code128` | `code-128`, `code_128` | linear | 1+ printable ASCII characters (0x20-0x7E) |
| `code39` | `code-39`, `code_39` | linear | `A-Z`, `0-9`, space, `- . $ / + %` |
| `ean13` | `ean`, `ean-13`, `ean_13`, `gtin13`, `gtin-13` | linear | 12 digits (check digit appended) or 13 digits (check digit verified) |
| `ean8` | `ean-8`, `ean_8`, `gtin8`, `gtin-8` | linear | 7 or 8 digits, as above |
| `upca` | `upc`, `upc-a`, `upc_a`, `gtin12`, `gtin-12` | linear | 11 or 12 digits, as above |
| `itf` | `interleaved2of5`, `i2of5`, `itf-14`, `itf14` | linear | Even number of digits (no check digit added) |
| `gs1-128` | `gs1`, `gs1_128`, `gs1128`, `ean128`, `ean-128`, `ucc128` | linear | Bracketed AIs: `(01)09501101530003(17)261231(10)LOT42` |
| `qr` | `qrcode`, `qr-code`, `qr_code` | matrix | Any text, UTF-8; error correction level M; auto version |
| `datamatrix` | `data-matrix`, `data_matrix`, `dm` | matrix | ASCII only (0x00-0x7F); ECC200 square symbols up to 144x144 |
| `pdf417` | `pdf-417`, `pdf_417` | matrix | Any text, UTF-8; up to 6 data columns, security level 2 |

### GS1-128 details

- Supported AIs: 00, 01, 02, 10, 11-13, 15-17, 20-22, 30, 37, 90-99, 240-242,
  250, 251, 253, 254, 310n-369n (measures), 400-403, 410-415, 420, 422,
  8003-8005, 8008, 8018, 8020, 8200.
- Fixed-length AIs must be exactly their length; variable-length AIs are
  bounded (e.g. AI 10 and 21 at most 20 characters).
- GTIN (01/02), SSCC (00), GLN (41x) and GSRN (8018) check digits are verified.
- An AI may appear only once.
- FNC1 separators are inserted automatically after variable-length AIs that
  are not last; the human-readable line shows the bracketed form.

---

## Operational endpoints

### `GET /health`

```json
{"status": "ok", "service": "epics-barcode-service", "version": "1.0.0"}
```

Always `200` while the process can serve requests. Used by the Docker
`HEALTHCHECK`.

### `GET /ready`

```json
{"status": "ready", "checks": {"render_code128": "ok", "render_qr": "ok"}}
```

`200` once the startup self-test (a Code 128 and a QR render) has succeeded;
`503 {"status": "not_ready", ...}` before startup completes or if the render
stack is broken.

### `GET /`

```json
{
  "service": "epics-barcode-service",
  "version": "1.0.0",
  "formats": ["code128", "code39", "ean13", "ean8", "upca", "itf", "gs1-128", "qr", "datamatrix", "pdf417"],
  "endpoints": {"barcode": "/barcode?value=EPICS-0001&format=code128", "diagnostics": "/diagnostics", "...": "..."}
}
```

---

## Diagnostics (read-only)

A dashboard at `GET /diagnostics` and three JSON endpoints expose
process-local request statistics. They are **GET-only**; nothing in this API
changes barcode behaviour, configuration or the recorded history. All
timestamps are UTC ISO-8601 with millisecond precision and a `Z` suffix.

### Scope and definitions

| Term | Definition |
|---|---|
| Workload request | Any request **except** `/health`, `/ready`, `/docs*`, `/redoc`, `/openapi.json`, `/diagnostics`, `/static/*` and `/api/diagnostics/*`. `/barcode`, `/generate`, `/formats`, `/types`, `/` and unknown paths (404s) are workload. The excluded sets are returned in the summary. |
| Successful | Final HTTP status `< 400` |
| Failed | Final HTTP status `>= 400` (including handled validation errors) or an unhandled exception (recorded as 500 even if no response could be sent) |
| Counted when | Exactly once, at request completion, in the request middleware |
| Caller | `id` = IP address or `unknown`; `source` = `direct_ip` (TCP peer), `trusted_proxy_ip` (right-most non-proxy address in `X-Forwarded-For`, only when the TCP peer is in `BARCODE_TRUSTED_PROXIES`), or `unknown` (no/invalid address). The service has no authentication, so no `authenticated` source is ever produced. |
| Scope | Process-local, in memory. Counters start at 0 when the process starts and are lost on restart. With `BARCODE_WORKERS > 1` every worker process has independent counters and a request is served by, and counted in, only one of them. |

Transactions never contain query strings, barcode values, request bodies or
headers. `detail` holds only the canonical format, image size and the error
code (`invalid_value`, `dimensions_too_small`, ...).

### Access

- `BARCODE_DIAGNOSTICS_ENABLED=false` removes all diagnostics routes (404).
- `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` (comma-separated IPs/CIDRs)
  restricts the dashboard, its assets and the API to those client networks;
  other clients receive `403 forbidden`. When empty (default) any client that
  can reach the service can read diagnostics, consistent with the service's
  existing no-authentication trust model. See the deployment guide before
  exposing the service beyond a trusted network.
- Diagnostics requests themselves are never counted as workload.

### `GET /api/diagnostics/summary`

```json
{
  "snapshot_at": "2026-12-21T21:10:40.602Z",
  "started_at": "2026-12-21T21:10:37.906Z",
  "uptime_seconds": 2.696,
  "process_id": 812,
  "scope": "process-local",
  "requests": {"total": 16, "successful": 13, "failed": 3},
  "rate": {
    "window_seconds": 60,
    "recent_requests": 16,
    "recent_per_second": 5.9356,
    "lifetime_per_second": 5.935633
  },
  "history": {"limit": 100, "stored": 16},
  "classification": {"success": "status < 400", "failed": "status >= 400 or unhandled exception"},
  "excluded_paths": ["/diagnostics", "/docs", "/health", "/openapi.json", "/ready", "/redoc"],
  "excluded_prefixes": ["/api/diagnostics", "/static/", "/docs/"]
}
```

- `uptime_seconds` is measured with a monotonic clock; `started_at` is the
  wall-clock UTC start time.
- `rate.recent_per_second` = workload requests completed in the last
  `window_seconds` (60) divided by `min(60, uptime)` (never less than 1 s), so
  a process younger than a minute reports its rate over its actual age.
  `lifetime_per_second` = `total / uptime_seconds` (0 when uptime is 0).
- `total = successful + failed` always holds.

### `GET /api/diagnostics/transactions?limit=N`

| Parameter | Default | Rule |
|---|---|---|
| `limit` | configured history limit | Integer `>= 1`; values above `BARCODE_DIAGNOSTICS_HISTORY_LIMIT` are capped to it. `0`, negatives and non-integers return `400 invalid_parameter`. |

```json
{
  "snapshot_at": "2026-12-21T21:10:40.620Z",
  "limit": 100,
  "history_limit": 100,
  "count": 2,
  "transactions": [
    {
      "timestamp": "2026-12-21T21:10:40.602Z",
      "method": "GET",
      "path": "/barcode",
      "status": 400,
      "success": false,
      "duration_ms": 0.74,
      "caller": {"id": "192.168.1.20", "source": "direct_ip"},
      "request_id": "d3afce98f2bd444a8075ef6a3c44de07",
      "detail": {"error": "invalid_value"}
    },
    {
      "timestamp": "2026-12-21T21:10:40.590Z",
      "method": "GET",
      "path": "/barcode",
      "status": 200,
      "success": true,
      "duration_ms": 2.31,
      "caller": {"id": "192.168.1.20", "source": "direct_ip"},
      "request_id": "ee1efdcb2f0e4a1f8d3c54916db45771",
      "detail": {"format": "code128", "width": "300", "height": "50"}
    }
  ]
}
```

Newest first. `timestamp` is the completion time.

### `GET /api/diagnostics/load?hours=H`

| Parameter | Default | Rule |
|---|---|---|
| `hours` | `24` | Integer 1-24; otherwise `400 invalid_parameter`. |

```json
{
  "snapshot_at": "2026-12-21T21:10:40.630Z",
  "history_start": "2026-12-21T21:10:37.906Z",
  "bucket_seconds": 300,
  "hours": 24,
  "buckets": [
    {"start": "2026-12-20T21:15:00.000Z", "total": 0, "success": 0, "failed": 0},
    {"start": "2026-12-21T21:10:00.000Z", "total": 16, "success": 13, "failed": 3}
  ]
}
```

- Always `hours x 12` buckets (288 for 24 h), oldest first, each starting on
  a UTC 5-minute boundary; the last bucket is the current, still-filling one.
- Buckets before `history_start` are necessarily zero (the process did not
  exist); the dashboard marks process start on the chart.
- Buckets older than 24 hours are discarded as new requests arrive; lifetime
  counters in the summary are not affected.

### `GET /diagnostics`, `GET /static/diagnostics.js|css`

The dashboard page and its two assets (`Cache-Control: no-store`). Subject to
the same access rules. Not part of the OpenAPI document.

---

## Errors

All errors are JSON:

```json
{
  "error": {"code": "invalid_value", "message": "EAN-13 check digit is invalid for '5901234123450'.", "param": "value"},
  "request_id": "2d0f4b0e8a7c4b1f9d1d2f1e6c3a9b77"
}
```

| HTTP | `error.code` | When |
|---|---|---|
| 400 | `missing_parameter` | `value` (or legacy `data`) absent |
| 400 | `invalid_parameter` | `scale`/`width`/`height`/`text` not parseable (non-integer, fractional, empty) or out of range (zero, negative, above the configured maximum) |
| 400 | `unsupported_format` | Unknown `format`/`type`; message lists supported names |
| 400 | `invalid_value` | Value violates the symbology rules, check digit wrong, too long for the symbology |
| 400 | `value_too_long` | Value longer than `BARCODE_MAX_VALUE_LENGTH` |
| 400 | `image_too_large` | Resulting bitmap would exceed `BARCODE_MAX_IMAGE_PIXELS` |
| 400 | `dimensions_too_small` | `width` or `height` cannot hold the symbol with its quiet zones (and text, if enabled); `param` names the dimension and the message states the minimum |
| 403 | `forbidden` | Diagnostics requested from a client network not in `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` |
| 404 | `not_found` | Unknown path |
| 405 | `method_not_allowed` | e.g. `POST /barcode` |
| 500 | `internal_error` | Unexpected failure; details are logged with the `request_id`, never returned |

`param` names the offending query parameter when applicable. Messages are
safe to show to end users.

## Request correlation

Send `X-Request-ID: <1-64 chars of [A-Za-z0-9._:-]>` to have the id echoed
in the response header, the JSON error body, every log line for that
request and the diagnostics transaction record. Otherwise a random id is
generated.

## Forwarded headers

`X-Forwarded-For` and `X-Forwarded-Proto` are honoured **only** when the TCP
peer is listed in `BARCODE_TRUSTED_PROXIES` (default `127.0.0.1`). From any
other peer they are ignored, so callers cannot spoof their identity in the
diagnostics or switch the scheme used in generated documentation URLs.
