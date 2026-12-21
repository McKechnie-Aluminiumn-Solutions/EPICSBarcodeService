# BS-003 Response: Exact Barcode Image Dimensions

| Field | Value |
|---|---|
| Task identifier | BS-003 |
| Original prompt filename | `prompts/BS-003-Exact-Barcode-Image-Dimensions.md` |
| Response filename | `prompts/BS-003-Exact-Barcode-Image-Dimensions.response.md` |
| Execution date | 2026-12-21 |
| Executed by | GitHub Copilot (coding agent) |
| **Execution status** | **COMPLETE** |

Legend: **[VERIFIED]** executed in this session with evidence below;
**[ASSUMPTION]** not verified; **[RECOMMENDATION]** suggested follow-up.

Filename note: Section 11 of the prompt names the response
`BS-003-exact-image-dimensions.response.md`, but the repository convention
(`AGENTS.md` §5.2, which "supersedes any conflicting convention") derives the
name from the executed prompt file by replacing only its final `.md`. The
executed file is `BS-003-Exact-Barcode-Image-Dimensions.md`, so this response
is `BS-003-Exact-Barcode-Image-Dimensions.response.md`.

---

## 1. Inspection findings (recorded before implementation)

### 1.1 Existing `height` implementation [VERIFIED by reading code and measuring output]

| Question | Finding before changes |
|---|---|
| What does `height` represent? | The **bar height** of linear symbologies (`render_linear` drew bars `options.height` px tall, then added margins and a text block). |
| Units | Device pixels. No DPI or millimetre conversion anywhere in the service. |
| Bars or complete image? | Bars only. The complete image was `margin + height + text_block + margin`. |
| Margins added after height? | Yes: `max(2, scale)` px above and below (6 px total at the default `scale=3`). |
| Does text increase the height? | Yes: `scale + ascent + descent` of the fitted font (20 px at `scale=3`), so a default request produced a 126 px image. |
| DPI / scaling effects? | None. `scale` is an integer pixel-per-module factor; python-barcode's millimetre-based `ImageWriter` is not used. |
| Format differences? | Linear formats honoured `height` as bar height; **QR, Data Matrix and PDF417 ignored `height` entirely** and returned their natural size. |
| Exact requested dimensions returned? | **No.** |
| Width parameter? | `/barcode` has none. Legacy `/generate` accepts `width`, but it is mapped to `scale = round(width/100)` (a bar-width hint), not a final image width; the prototype used it the same approximate way. It was **not** redefined. |
| Output formats | PNG only. No SVG output exists. |

### 1.2 Actual output dimensions before changes [VERIFIED]

Measured with `generate_barcode()` (default `scale`, `text=true` unless noted):

| Format | no `height` | `height=50` | `height=100` | `height=200` | `height=50`, `text=false` |
|---|---|---|---|---|---|
| code128 (`123456789`) | 363 x 126 | 363 x **76** | 363 x **126** | 363 x **226** | 363 x **56** |
| code39, ean13, ean8, upca, itf, gs1-128 | w x 126 | w x 76 | w x 126 | w x 226 | w x 56 |
| qr (`https://example.com`) | 264 x 264 | 264 x 264 | 264 x 264 | 264 x 264 | 264 x 264 |
| datamatrix (`EPICS-0001`) | 144 x 144 | 144 x 144 | 144 x 144 | 144 x 144 | 144 x 144 |
| pdf417 (`EPICS-0001`) | 525 x 39 | 525 x 39 | 525 x 39 | 525 x 39 | 525 x 39 |

### 1.3 Root cause

`height` was designed in BS-001 as the bar height, and the canvas height was
computed *after* adding margins and text. Matrix renderers never consulted
`height`. The library layer was not at fault: all rasterisation is already
done by the service's own Pillow code, which can produce any exact canvas
size directly - no library capability was missing and no library was
replaced.

### 1.4 Compatibility assessment (documented before changing semantics)

- `/barcode` was introduced by BS-001 in a single commit earlier the same
  day; there are no released consumers of its `height` semantics
  [ASSUMPTION: no external integrations exist yet - none are recorded in the
  repository].
- Legacy `/generate` `height` in the prototype (`barcode_api.py`) was
  `module_height = max(height/10, 10)` **millimetres** - an approximate hint
  that never produced a predictable pixel size, so no consumer could have
  depended on an exact pixel result there either.
- The prompt's objective explicitly requires `height` to describe the
  delivered image, and forbids unnecessary new parameters.

Conclusion: redefining `height` as the exact delivered image height is the
backward-compatible resolution available (URLs keep working; only the pixel
result changes), so the correction was implemented rather than deferred for a
decision. The impact is documented in the integration guide's migration
table.

## 2. Implementation

### 2.1 Files modified

| File | Change |
|---|---|
| `src/barcode_service/barcodes/models.py` | `RenderOptions.height` is now `int \| None` (exact image height; `None` = natural size for matrix); added `scale_explicit`; `EncodedSymbol.is_square`. |
| `src/barcode_service/barcodes/linear.py` | Canvas is exactly `height` tall: margins and the text line are reserved first, bars fill the remainder (minimum `MIN_BAR_HEIGHT = 10` px). Font fitting now also respects the height budget (down to 7 px). `minimum_height()` helper; raises `DimensionsTooSmallError` with the minimum. `linear_dimensions()` returns the exact size. |
| `src/barcode_service/barcodes/matrix.py` | `natural_modules()`, `check_fits()`, exact `matrix_dimensions()`; `render_matrix()` centres the integer-scaled symbol on the canvas (square canvas for QR/Data Matrix, natural width for PDF417). Never resamples. |
| `src/barcode_service/barcodes/service.py` | `resolve_options()` applies `default_height` only to linear formats and clamps the format's default `scale` into the configured range; `_fit_matrix_scale()` picks the largest integer scale that fits when `scale` is omitted; `check_fits` before the pixel budget; invariant check `image.height == options.height`. |
| `src/barcode_service/errors.py` | New `DimensionsTooSmallError` (`code="dimensions_too_small"`, `param="height"`, carries `minimum`). |
| `src/barcode_service/api/routes.py` | OpenAPI descriptions for `height` and legacy `width`. No parameter names, routes, status codes or headers changed. |
| `src/barcode_service/app.py` | Startup self-test uses `height=40, text=false` (valid under the new semantics). |
| `tests/unit/test_generation.py`, `tests/api/test_api.py` | Expectations updated to the new semantics; boundary cases (0, negative, non-numeric, too small) added to the API error-contract test. |
| `tests/unit/test_dimensions.py` | **New** - exact-dimension suite (see §3). |
| `documentation/api-reference.md` | `height` definition, image-geometry section (exact-size guarantee, width derivation, scale selection, minimum heights, worked sizes, PNG-only / SVG note), `dimensions_too_small` error. |
| `documentation/user-guide.md` | `height` meaning, examples, minimums, new error row. |
| `documentation/integration-guide.md` | HTML example, reporting guidance (request exact height, avoid resampling), migration-table note, operational contract. |
| `documentation/architecture.md` | Generation flow and exact-height canvas design point. |
| `documentation/deployment-guide.md` | `BARCODE_*_HEIGHT` descriptions, troubleshooting row; Compose examples now show the established host port 8099. |
| `README.md` | Feature bullet, examples, troubleshooting row, Compose port 8099. |
| `skills/barcode-development/SKILL.md`, `skills/api-maintenance/SKILL.md`, `skills/docker-deployment/SKILL.md` | Rendering invariant, new error code, 8099 port note. |
| `prompts/README.md` | History row. |

Not modified: `compose.yaml`, `Dockerfile`, `.dockerignore`, `.env.example`
(the user's own uncommitted change to 8099 was left as-is), `config.py`
(variable names unchanged), `IMPORT/` [VERIFIED: 0 files modified in the
last 24 h; `git status` clean for IMPORT].

### 2.2 Rendering changes

- **Linear**: layout top-to-bottom = margin (`max(2, scale)`), bars, optional
  text block, margin, inside a canvas of exactly `height`. Bar width, module
  alignment and the 10-module quiet zones are untouched. If the text does not
  fit the height budget the font is reduced to 7 px before failing.
- **Matrix**: the symbol is rasterised at an integer scale and pasted,
  centred, onto a canvas of the requested height. If `scale` is omitted the
  largest scale that fits (capped by `BARCODE_MAX_SCALE`) is chosen; any
  remainder is extra white margin. If `scale` is given it is honoured or
  rejected. Modules are never non-integer; quiet zones are never cropped;
  no resampling of a finished image occurs anywhere.
- **Width** is never adjusted to a request; it follows from data and scale
  and is reported in `X-Image-Width`.

### 2.3 Compatibility considerations

| Aspect | Status |
|---|---|
| Endpoints, parameter names, HTTP methods, headers, error envelope | Unchanged |
| `height` on `/barcode` and `/generate` | **Semantics changed**: bar height -> exact image height. Same URL now yields an image shorter by margins + text (e.g. default 126 -> 100 px). Documented in the integration guide. |
| Matrix formats | `height` now has an effect (previously ignored). Without `height` output is byte-identical to before. |
| Legacy `width` | Unchanged (scale hint). Explicitly documented as not the final width. |
| Error contract | Additive: new code `dimensions_too_small` (HTTP 400, `param=height`). Requests that previously rendered a tiny but valid image (e.g. `height=10`) now may return this error when the result would not be readable. |
| Defaults | `BARCODE_DEFAULT_HEIGHT` (100) now produces a 100 px image for linear formats. Default `scale` is clamped to `BARCODE_MIN/MAX_SCALE` instead of erroring when an administrator lowers the maximum below a format default (small related fix). |
| Docker / networking | Unchanged. Established mapping `8099:8000` preserved. |
| SVG | Not supported by the service; relationship between `width`/`height` attributes and `viewBox` documented in the API reference for any future SVG work. |

## 3. Validation

### 3.1 Automated tests [VERIFIED]

Command: `.\.venv\Scripts\python.exe -m pytest -q -W error::UserWarning -W error::DeprecationWarning`
(Windows, Python 3.13.9, pytest 9.2.0).

- Without Docker: **242 passed, 0 failed, 5 skipped** (Docker tests) in 0.84 s.
- Docker suite (`BARCODE_DOCKER_TESTS=1 pytest -m docker`): **5 passed** in 16.87 s.
- Total: **247 passed, 0 failed**.

New `tests/unit/test_dimensions.py` (92 tests), each property asserted separately:

| Group | What is checked |
|---|---|
| `test_exact_height_all_formats` (30) | All 10 formats x `height` 50/100/200: PNG decodes with Pillow and `png.height == height` exactly. **Image generation + exact dimension compliance.** |
| `test_exact_height_images_remain_decodable` (30) | Same 30 images decoded with zxing-cpp; decoded text equals the input (check digit appended for EAN/UPC). **Barcode readability.** |
| Text on/off x heights 36/50/100/200/1000 (10) | Exact height and decodable with and without the human-readable line. |
| Scales 1/2/3/5/8 (5) | Exact height; width `= (modules + 20) x scale`; decodable. |
| Defaults | Linear default = `BARCODE_DEFAULT_HEIGHT` (100) and configurable; matrix without `height` keeps natural size (QR 232 x 232, PDF417 39 px tall). |
| Square canvas (QR, DM at 37/50/99/200) | Image is `h x h`, contains only pure black/white pixels (no resampling), decodes. |
| PDF417 | `height=50` -> 525 x 50 (centred), `height=100` -> 1225 x 100 (auto scale 7), decodes. |
| Explicit scale + height | QR `scale=8, height=300` -> 300 x 300 with 18 px white bands top/bottom. |
| Too small | Linear with text (min 28 at scale 3), without text (min 16), QR auto (min 29 for version 1), QR explicit scale (reports 264 and 29), each verified inclusive at the minimum; `max_scale` cap respected. |
| HTTP | `/barcode` heights 50/100/200: body height, `X-Image-Height`, `X-Image-Width`, decode; missing `height` defaults; `dimensions_too_small` error contract; legacy `/generate` `height` 50/100/200 exact and decodable. |

Boundary cases in `tests/api/test_api.py::test_client_errors_use_consistent_contract`:
`height=0`, `height=-50`, `height=fifty` -> `400 invalid_parameter`;
`height=5000` -> `400 invalid_parameter` (above `BARCODE_MAX_HEIGHT`);
`height=12` -> `400 dimensions_too_small`. Missing `height` covered by the
defaults tests.

### 3.2 Requested vs actual dimensions after the change [VERIFIED, through the Compose deployment on port 8099]

| Format (value) | h=50 | h=100 | h=200 | Decoded |
|---|---|---|---|---|
| code128 (`123456789`) | 363 x **50** | 363 x **100** | 363 x **200** | OK x3 |
| code39 (`EPICS-0001`) | 633 x 50 | 633 x 100 | 633 x 200 | OK x3 |
| ean13 (`590123412345`) | 345 x 50 | 345 x 100 | 345 x 200 | OK x3 (`5901234123457`) |
| ean8 (`9638507`) | 261 x 50 | 261 x 100 | 261 x 200 | OK x3 (`96385074`) |
| upca (`03600029145`) | 345 x 50 | 345 x 100 | 345 x 200 | OK x3 (`0036000291452`) |
| itf (`12345678901231`) | 783 x 50 | 783 x 100 | 783 x 200 | OK x3 |
| gs1-128 (`(01)09501101530003(17)261231(10)LOT42`) | 825 x 50 | 825 x 100 | 825 x 200 | OK x3 |
| qr (`https://example.com`) | 50 x 50 | 100 x 100 | 200 x 200 | OK x3 |
| datamatrix (`EPICS-0001`) | 50 x 50 | 100 x 100 | 200 x 200 | OK x3 |
| pdf417 (`EPICS-0001`) | 525 x 50 | 1225 x 100 | 2625 x 200 | OK x3 |

`X-Image-Height` matched the PNG height in all 30 cases;
`Content-Type: image/png` in all cases. Legacy
`/generate?data=LEGACY&type=code128&height=50` -> 363 x 50.
`/barcode?value=x&format=qr&height=20` -> `400 {"code":"dimensions_too_small",
"message":"height=20 is too small for this symbol; it needs at least 29 pixels
including quiet zones.","param":"height"}`.

### 3.3 Barcode readability

All 30 size/format combinations above, plus the text on/off, scale and
square-canvas cases, decode with zxing-cpp to the expected value. PDF417 at
`scale=1` remains below the reference decoder's resolution for short values
(pre-existing, documented); auto-scaling from `height` never selects scale 1
for PDF417 unless the height is below 26 px.

### 3.4 Docker validation [VERIFIED]

1. Automated tests: 242 passed (above).
2. `docker compose up -d --build` rebuilt the image and recreated the
   container `epics-barcode-service` (the previously running container on
   8099 was replaced by the corrected build).
3. Container reached `healthy` in ~6 s; `docker compose ps` shows
   `Up (healthy) 0.0.0.0:8099->8000/tcp`.
4. `GET http://localhost:8099/health` -> `{"status":"ok",...}`.
5. 30 barcode requests through port 8099 (table in §3.2) - all exact and
   decodable; legacy and error cases verified.
6. Container logs show JSON access lines for the requests.
7. The container was **left running** on 8099 as the deployed instance (the
   prompt describes it as the established deployment). The isolated pytest
   container (`epics-barcode-service-test`, random port) was stopped by the
   test fixture.

Port mapping `8099:8000` was not modified.

## 4. Outstanding issues

- **Unsupported scenarios**: there is no final-image `width` parameter; width
  is always derived from data and `scale`. Requests needing an exact width
  must choose `scale` and read `X-Image-Width` [RECOMMENDATION: if an exact
  width is required, a future prompt could add horizontal padding to a
  requested width without changing module geometry]. SVG output does not
  exist.
- **Minimum dimension restrictions** (defaults): linear 16 px without text /
  28 px with text at `scale=3` (margins grow with `scale`); QR
  `(modules+8) x scale` (29 px minimum); Data Matrix `(modules+4) x scale`
  (14 px minimum); PDF417 `(rows x 3 + 4) x scale` (13 px minimum). Requests
  below these return `400 dimensions_too_small` with the exact minimum.
- **Compatibility concerns**: existing `/barcode` or `/generate` URLs with
  `height` now return shorter images (bars + margins + text now fit inside
  `height`). Consumers that reserved layout space from the previous output
  should re-measure; `X-Image-Height` is authoritative. Very small previous
  heights (< 16/28 px) now fail instead of rendering.
- **Tests not executed**: none of the implemented tests were skipped in the
  final run. No commercial reporting product was exercised [ASSUMPTION
  unchanged from BS-001].
- The user's uncommitted `.env.example` comment says "container always
  listens on 8099"; the container listens on 8000 and 8099 is the host port.
  Left untouched because it is the user's in-progress edit
  [RECOMMENDATION: correct the comment before committing].

## 5. Final status

**COMPLETE.**

- Existing behaviour verified and recorded (§1).
- Compatible correction implemented without new parameters, route, Docker or
  library changes (§2).
- Exact output dimensions tested for every format at 50/100/200 px and at
  boundaries, with readability verified independently (§3).
- Documentation updated (§2.1).
- Response file written as `prompts/BS-003-Exact-Barcode-Image-Dimensions.response.md`,
  directly in `./prompts/`, derived from the executed prompt filename.
