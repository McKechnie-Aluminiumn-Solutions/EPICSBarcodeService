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
| `height` | integer | no | `BARCODE_DEFAULT_HEIGHT` (100) | Bar height in pixels. Linear symbologies only; ignored for QR, Data Matrix and PDF417. Range `BARCODE_MIN_HEIGHT`..`BARCODE_MAX_HEIGHT` (default 10..1000). |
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

Linear symbologies: width = `(modules + 20) x scale` (10-module quiet zone
each side); height = `height` + small vertical margins + text block when
`text=true`. Matrix symbologies: `(modules + 2 x quiet) x scale` square (QR
quiet zone 4, Data Matrix 2); PDF417 rows are 3 modules tall.

Typical default outputs:

| Request | Size |
|---|---|
| `value=EPICS-0001&format=code128` | 462 x 126 |
| `value=590123412345&format=ean13` | 345 x 126 |
| `value=https://example.com&format=qr` | 264 x 264 |
| `value=EPICS-0001&format=datamatrix` | 144 x 144 |
| `value=EPICS-0001&format=pdf417` | 525 x 39 |

### Examples

```bash
curl -o code.png "http://localhost:8000/barcode?value=EPICS-0001&format=code128"
curl -o ean.png  "http://localhost:8000/barcode?value=590123412345&format=ean13&scale=4&height=150"
curl -o qr.png   "http://localhost:8000/barcode?value=https%3A%2F%2Fexample.com&format=qr&scale=10"
curl -o gs1.png  "http://localhost:8000/barcode?value=(01)09501101530003(17)261231(10)LOT42&format=gs1-128"
curl -o bare.png "http://localhost:8000/barcode?value=NO-TEXT&format=code39&text=false"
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
| `width` | `scale` | `scale = max(1, round(width / 100))`, so the legacy default `width=300` gives `scale=3` |
| `height` | `height` | Bar height in pixels |
| `output_format` | - | `image` (default) returns PNG; `base64` returns JSON |

`output_format=base64` response (`application/json`):

```json
{"image": "<base64 PNG>", "media_type": "image/png", "width": 462, "height": 126, "format": "code128"}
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
  "endpoints": {"barcode": "/barcode?value=EPICS-0001&format=code128", "...": "..."}
}
```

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
| 400 | `invalid_parameter` | `scale`/`height`/`text` not parseable or out of range |
| 400 | `unsupported_format` | Unknown `format`/`type`; message lists supported names |
| 400 | `invalid_value` | Value violates the symbology rules, check digit wrong, too long for the symbology |
| 400 | `value_too_long` | Value longer than `BARCODE_MAX_VALUE_LENGTH` |
| 400 | `image_too_large` | Resulting bitmap would exceed `BARCODE_MAX_IMAGE_PIXELS` |
| 404 | `not_found` | Unknown path |
| 405 | `method_not_allowed` | e.g. `POST /barcode` |
| 500 | `internal_error` | Unexpected failure; details are logged with the `request_id`, never returned |

`param` names the offending query parameter when applicable. Messages are
safe to show to end users.

## Request correlation

Send `X-Request-ID: <1-64 chars of [A-Za-z0-9._:-]>` to have the id echoed
in the response header, the JSON error body and every log line for that
request. Otherwise a random id is generated.
