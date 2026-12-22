---
name: api-maintenance
description: Maintain the EPICS Barcode Service HTTP endpoints, parameters, response headers, error contract and OpenAPI documentation while preserving integration compatibility.
---

# API Maintenance

Use this skill for changes under `src/barcode_service/api/`, `app.py`,
`errors.py` or `middleware.py`, and whenever a change alters what HTTP
clients observe.

## Contract to preserve

| Route | Contract |
|---|---|
| `GET/HEAD /barcode` | `value` (required), `format` (default `code128`), `scale`, `width` (exact image width in px), `height` (exact image height in px), `text` -> `image/png` |
| `GET/HEAD /generate` | Legacy: `data` (required), `type` / `barcode_type`, `width` (-> `scale=round(width/100)`, **not** an exact width), `height`, `output_format=image|base64` |
| `GET /formats` | `{"formats": [FormatInfo...]}` in registry order |
| `GET /types` | `{"supported_types": [sorted identifiers]}` |
| `GET /health` | `{"status":"ok","service":...,"version":...}` always 200 |
| `GET /ready` | 200 `ready` / 503 `not_ready` with `checks` |
| `GET /` | Service descriptor |
| `GET /api/diagnostics/summary`, `/transactions?limit=`, `/load?hours=` | Read-only JSON diagnostics (process-local); GET only; guarded by `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS`; removed when `BARCODE_DIAGNOSTICS_ENABLED=false` |
| `GET /diagnostics`, `/static/diagnostics.{js,css}` | Dashboard page and assets (not in OpenAPI) |

Image responses carry `Content-Disposition`, `Cache-Control`,
`X-Barcode-Format`, `X-Image-Width`, `X-Image-Height`, `X-Request-ID`.

Error responses are always:

```json
{"error": {"code": "<snake_case>", "message": "<safe text>", "param": "<optional>"}, "request_id": "<id>"}
```

with codes `missing_parameter`, `invalid_parameter`, `unsupported_format`,
`invalid_value`, `value_too_long`, `image_too_large`, `dimensions_too_small`, `forbidden`, `not_found`,
`method_not_allowed`, `internal_error`. Client errors are HTTP 400 (403 for
the diagnostics network guard); never leak exception text in 500s.

## Diagnostics accounting (do not break)

- Every request is counted once in `RequestContextMiddleware`'s `finally`
  block; do not add per-route counting.
- New routes are workload by default. If a new route is operational
  (probe/doc/diagnostic) add it to `EXCLUDED_PATHS`/`EXCLUDED_PREFIXES` in
  `diagnostics/collector.py` and to the documented exclusion list.
- New error codes must flow through `error_response()` so the code lands on
  `scope["state"]["error_code"]` and therefore in the transaction `detail`.
- Never put query values, bodies or headers into transaction records; only
  the response-header detail (`format`, `width`, `height`) and the error code.
- Diagnostics routes stay GET-only and must keep the `require_diagnostics_access`
  dependency.

## Rules

- Additive changes only on existing routes: new optional parameters, new
  response fields, new headers. Do not rename or remove parameters, change
  defaults, or change status codes without an explicit prompt instruction
  and a documented migration note in `documentation/integration-guide.md`.
- New barcode options belong in `generate_barcode()` keyword arguments and
  `RenderOptions`, validated in `service.resolve_options()` so both
  `/barcode` and `/generate` benefit.
- New client-error situations: add a `BarcodeError` subclass in `errors.py`
  with a stable `code`; the handler maps it automatically.
- Keep route functions synchronous `def` (CPU-bound work runs on the
  threadpool).
- Add `HEAD` for any new image route via `router.add_api_route(...,
  methods=["HEAD"], include_in_schema=False)` to avoid duplicate OpenAPI
  operation ids.
- Use `Annotated[..., Query(description=...)]` so `/docs` stays informative;
  response models live in `api/schemas.py`.
- Access logging and request ids come from `RequestContextMiddleware`; do not
  add per-route logging of query values.

## Tests

`tests/api/test_api.py` is the contract test. For any change:

1. Add a test that would fail without the change (status, headers, body
   shape, and decoded image via the `decoder` fixture where an image is
   returned).
2. Keep `test_client_errors_use_consistent_contract` passing - extend its
   parameter list for new error cases.
3. Run `pytest tests/api` and `pytest` (full) and record counts in the prompt
   response file.

## Documentation to update

- `documentation/api-reference.md` (always, for any observable change)
- `README.md` API examples / features
- `documentation/user-guide.md` and `documentation/integration-guide.md`
  when user-facing behaviour or migration notes change
- OpenAPI is generated; verify with `GET /openapi.json` in a test or
  manually at `/docs`.

Finally write the prompt response file per `AGENTS.md` Section 5.
