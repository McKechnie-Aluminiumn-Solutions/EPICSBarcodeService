---
name: barcode-development
description: Add or change barcode symbologies, value validation, GS1 handling and image rendering in the EPICS Barcode Service, with decode-verified tests.
---

# Barcode Development

Use this skill when a task touches `src/barcode_service/barcodes/` - adding a
symbology, changing validation rules, adjusting rendering geometry, or fixing
a generation bug.

## How generation works

`barcodes/service.py::generate_barcode()` runs a fixed pipeline:

```
resolve_format -> length guard -> resolve_options -> validator -> encoder
-> dimension estimate (pixel budget) -> render -> PNG
```

- `registry.py` holds the `FORMATS` tuple of `FormatSpec` (name, aliases,
  kind `linear`/`matrix`, value rules text, default scale, `validator`,
  `encoder`). Alias lookup is case-insensitive.
- `validation.py` validators return the value to encode (possibly normalised,
  e.g. with a computed check digit) or raise `InvalidValueError` with a
  user-safe message.
- `linear.py` encoders use `python-barcode` **only** for `build()` module
  patterns and `get_fullcode()` text; `render_linear()` draws them with
  exact `scale` pixels per module, a 10-module quiet zone and optional text.
- `matrix.py` encoders return 0/1 row grids (`qrcode`, `ppf-datamatrix`,
  `pdf417gen`); `render_matrix()` scales them with nearest-neighbour.
- `gs1.py` parses bracket notation against `AI_RULES`, verifies check digits
  and builds the Code 128 payload with FNC1 separators.
- All request-attributable failures are `BarcodeError` subclasses
  (`errors.py`) and become HTTP 400 automatically.

## Adding a symbology

1. Write a validator in `validation.py` (regex + length + check digit as the
   symbology requires). Prefer rejecting over silently correcting input.
2. Write an encoder returning `EncodedSymbol`:
   - linear: pattern string of `'1'`/`'0'` and the human-readable text;
   - matrix: list of rows, set `quiet_zone_modules` and `row_ratio`.
   Translate library exceptions into `InvalidValueError`.
3. Add a `FormatSpec` to `FORMATS` in `registry.py` with sensible aliases and
   a `default_scale` (3 for linear/PDF417, 8 for compact matrix codes). Keep
   names lowercase.
4. Tests in `tests/unit/test_generation.py`:
   - add the format to the `sample` map in `test_every_format_renders_valid_png`;
   - add `DECODE_CASES` entries so zxing-cpp decodes the image back to the
     input (this is the proof that the symbol is correct);
   - add invalid-value cases to `test_invalid_values_are_rejected`.
5. Update `documentation/api-reference.md` (formats table), `README.md`
   (supported formats), `documentation/user-guide.md` (choosing a format).
6. If a new runtime dependency is unavoidable, pin it in `requirements.txt`,
   add a range in `pyproject.toml`, and prefer pure-Python packages (the
   Docker image has no native barcode libraries).

## Rendering rules to preserve

- Integer pixels per module; never resample with anti-aliasing.
- Keep quiet zones (10 modules linear, 4 QR, 2 Data Matrix/PDF417).
- Output stays black-on-white PNG (`image/png`); dimensions must be
  predictable from modules and `scale`.
- Respect `Settings` limits; compute exact dimensions **before** allocating.
- `width` and `height` are the exact delivered image size for every format
  (BS-003 / BS-003.A). `service._fit()` chooses the scale and rejects
  infeasible requests before rendering; linear renderers must fit margins +
  bars (>= `MIN_BAR_HEIGHT`) + optional text inside `height` and centre the
  symbol in `width`; matrix renderers centre an integer-scaled symbol on the
  canvas. Raise `DimensionsTooSmallError` with the minimum rather than
  shrinking modules, cropping quiet zones or resampling. `text` applies to
  linear symbologies only. Set `FormatSpec.min_auto_scale` if a symbology is
  unreadable below some module size (PDF417 uses 2).
- Any new renderer must keep `image.width == options.width` and
  `image.height == options.height` when those are set; `generate_barcode()`
  asserts this invariant.

## Validation

```bash
pytest tests/unit                     # generation + GS1 + config
pytest tests/api                      # confirms HTTP contract unchanged
```

Use the `decoder` fixture (`tests/conftest.py`) in new tests; do not assert
only on status codes or byte lengths. Report pass/fail counts in the prompt
response file (`prompts/<prompt>.response.md`, see `AGENTS.md` Section 5).

## Known constraints

- `ppf-datamatrix` is ASCII-only and raises a generic `ValueError` on
  overflow; the validator enforces ASCII first so the encoder error means
  "too long".
- `pdf417gen` needs >= 3 rows; `encode_pdf417` reduces columns for short
  values. PDF417 at `scale=1` is below reliable reader resolution.
- `python-barcode`'s `"gs1"` key is ISBN-13, not GS1-128; always use
  `gs1_128`.
