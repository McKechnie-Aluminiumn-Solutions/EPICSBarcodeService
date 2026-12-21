# BS-003: Exact Barcode Image Dimensions

## Objective

Inspect the existing EPICS Barcode Service to determine whether the image returned by the API has the exact dimensions requested by the caller.

The service already supports a `height` parameter.

The requirement is that the **delivered image must have the requested pixel height**, not merely that the barcode rendering engine receives a height setting.

Example:

`/barcode?value=123456789&format=code128&height=50`

For this request, the returned raster image must be exactly 50 pixels high.

Where a width parameter is supported and specifies the final image width, the returned image must also match that requested width.

Do not assume the existing implementation is incorrect. Inspect and verify it first.

---

## 1. Inspect the Existing Implementation

Review:

- API parameter handling.
- Barcode rendering libraries.
- Height and width calculations.
- Image output generation.
- Quiet zones.
- Margins and padding.
- Human-readable text.
- Image encoding.
- Existing tests.

Determine:

1. What does `height` currently represent?
2. Is it measured in pixels or another unit?
3. Does it control the barcode bars or the complete image?
4. Are margins added after height calculation?
5. Does human-readable text increase the image height?
6. Are image dimensions affected by DPI or scaling?
7. Do different barcode formats behave differently?
8. Does the API return the exact requested dimensions?

Record the findings before implementing changes.

---

## 2. Required API Behaviour

The requested dimensions must describe the **final delivered image**, not an intermediate barcode representation.

For example:

| Request | Required Output |
|---|---|
| `height=50` | Image height exactly 50 pixels |
| `height=100` | Image height exactly 100 pixels |
| `height=200` | Image height exactly 200 pixels |

If an existing `width` parameter represents final image width, it must also be honoured exactly.

Do not introduce or redefine a width parameter without inspecting its existing meaning and compatibility implications.

The exact-size guarantee applies to raster image output.

For SVG output, investigate and document the appropriate relationship between SVG dimensions, `viewBox`, and rendered display size.

---

## 3. Barcode Integrity

Exact dimensions must not compromise barcode readability.

Preserve:

- Barcode proportions.
- Required quiet zones.
- Module alignment.
- Human-readable text where enabled.
- Appropriate contrast.
- Symbology-specific requirements.

Avoid blindly resizing the completed image.

In particular:

- Do not introduce non-integer scaling that blurs barcode edges.
- Do not crop required quiet zones.
- Do not distort two-dimensional symbols.
- Do not stretch barcode modules inconsistently.
- Do not remove required barcode elements simply to satisfy a requested dimension.

Prefer adjusting the barcode renderer's layout, scaling, margins, and output canvas.

Where appropriate, use a fixed-size output canvas and position the barcode within it.

The resulting image must still be suitable for barcode scanning.

---

## 4. Exact Dimension Strategy

Inspect the capabilities of the existing rendering library.

Determine whether it can produce exact final dimensions directly.

If supported, use that capability.

Otherwise, implement an appropriate final-image composition process.

A possible approach is:

1. Parse the requested dimensions.
2. Determine the required quiet zones and other rendering constraints.
3. Calculate the available barcode drawing area.
4. Generate the barcode at an appropriate resolution.
5. Place the generated barcode on an output canvas matching the requested dimensions.
6. Preserve required margins and module geometry.
7. Encode the final image.
8. Verify the actual output dimensions.

Do not implement this approach automatically if the existing renderer already provides a better solution.

The final method must be appropriate for each supported barcode format.

---

## 5. Handling Impossible Dimensions

Some requested dimensions may be too small to produce a valid barcode.

For example, a long Code 128 value may require more horizontal pixels than the requested image width can provide.

Similarly, a QR Code may require a minimum image size to preserve its modules and quiet zones.

When a requested size cannot produce a valid barcode:

1. Do not silently return an incorrectly sized image.
2. Do not silently distort the barcode.
3. Do not remove required quiet zones.
4. Return an appropriate client error.
5. Explain why the dimensions cannot be satisfied.
6. Where practical, identify the minimum acceptable dimension.

Prefer an explicit validation error over generating an unreadable barcode.

---

## 6. Compatibility Requirements

Preserve:

- Existing API endpoints.
- Existing query parameter names.
- Supported barcode symbologies.
- Existing image formats.
- Existing error handling conventions.
- Existing Docker configuration.
- Existing integration contracts wherever possible.

Investigate whether changing the meaning of `height` could affect existing consumers.

If the existing `height` parameter currently represents bar height rather than final image height, document the compatibility impact before changing its semantics.

Prefer a backward-compatible solution where possible.

Do not introduce unnecessary new API parameters.

If a compatibility conflict cannot be resolved safely, document the options and request a decision rather than silently changing established behaviour.

---

## 7. Testing Requirements

Implement automated tests that inspect the actual generated image.

Do not rely solely on HTTP response codes.

### 7.1 Exact Height Tests

Test at least:

- `height=50`
- `height=100`
- `height=200`

Decode the returned image and verify its actual pixel height.

The expected result must match exactly.

No tolerance is permitted.

### 7.2 Width Tests

Where final image width is configurable, test exact width compliance.

### 7.3 Barcode Format Tests

Test every supported barcode format.

The existing service reports support for:

- Code 128
- Code 39
- EAN-13
- EAN-8
- UPC-A
- ITF
- GS1-128
- QR Code
- Data Matrix
- PDF417

Confirm these against the current implementation.

Test representative valid values for each supported format.

### 7.4 Barcode Readability

Where practical, decode the generated barcode images and verify that they contain the expected values.

Distinguish:

- Image generation success.
- Exact dimension compliance.
- Barcode decoding success.

A correctly sized image is not automatically a valid or readable barcode.

### 7.5 Boundary Tests

Include:

- Missing height.
- Zero height.
- Negative height.
- Non-numeric height.
- Excessively large height.
- Dimensions too small for valid barcode rendering.
- Human-readable text enabled.
- Human-readable text disabled.
- Different margin configurations.

Preserve existing default behaviour unless a change is explicitly justified.

---

## 8. Docker Validation

After implementing any required corrections:

1. Run the automated tests.
2. Build the Docker image.
3. Start the container using the existing Docker Compose configuration.
4. Verify the service health endpoint.
5. Request barcode images through the published HTTP port.
6. Decode the returned images and verify their actual dimensions.
7. Verify barcode readability where practical.

The established deployment uses:

- External port: `8099`
- Internal application port: `8000`
- Port mapping: `8099:8000`

Preserve this configuration.

Do not modify the established port mapping.

Do not deploy to external infrastructure.

---

## 9. Documentation

Update the relevant documentation:

- `documentation/api-reference.md`
- `documentation/user-guide.md`
- `documentation/integration-guide.md`
- `documentation/architecture.md`, if the rendering architecture changes.

Document:

1. The meaning of `height`.
2. Whether dimensions are expressed in pixels.
3. How margins and human-readable text are handled.
4. Exact-size guarantees.
5. Supported image formats.
6. Minimum dimension restrictions.
7. Error behaviour.
8. Any compatibility considerations.

Documentation must reflect verified implementation behaviour.

---

## 10. Scope Control

This is a narrowly scoped correction to barcode image dimension handling.

Do not:

- Replace the application framework.
- Replace the barcode rendering library without demonstrated necessity.
- Redesign the API.
- Modify unrelated barcode functionality.
- Introduce a frontend.
- Change Docker networking.
- Modify the original `./IMPORT` implementation.
- Perform unrelated refactoring.

Follow the existing repository `AGENTS.md` instructions.

---

## 11. Mandatory Execution Response

This task must produce:

`prompts/BS-003-exact-image-dimensions.response.md`

The response must include:

### Inspection Findings

- Existing height implementation.
- Actual output dimensions before changes.
- Root cause of any discrepancy.

### Implementation

- Files modified.
- Rendering changes.
- Compatibility considerations.

### Validation

- Requested dimensions.
- Actual dimensions.
- Barcode formats tested.
- Barcode readability results.
- Docker validation results.

### Outstanding Issues

- Unsupported scenarios.
- Minimum dimension restrictions.
- Compatibility concerns.
- Tests not executed.

### Final Status

Use one of:

- COMPLETE
- PARTIALLY COMPLETE
- FAILED
- BLOCKED

The response filename must follow the established convention:

`filename.md` → `filename.response.md`

The response must be written directly into `./prompts/`.

---

## 12. Execution Authorization

Proceed with inspection and testing.

If the existing implementation already delivers exact requested dimensions, do not modify the implementation unnecessarily.

If a discrepancy is confirmed and can be corrected without breaking established API contracts, implement the correction and validate it.

If correcting the discrepancy requires changing the established meaning of an API parameter or introduces a material compatibility conflict, document the findings and proposed resolution before implementing that breaking change.

Do not stop at an investigation if a safe, compatible correction is available.

The task is complete when:

1. Existing behaviour has been verified.
2. Required compatible corrections have been implemented.
3. Exact output dimensions have been tested.
4. Barcode integrity has been assessed.
5. Documentation has been updated.
6. The mandatory response file has been created.