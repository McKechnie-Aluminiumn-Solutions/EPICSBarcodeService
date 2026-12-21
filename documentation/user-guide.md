# User Guide

## What the service does

The EPICS Barcode Service produces barcode images on demand over HTTP. You
give it a value and a barcode format in a URL; it returns a PNG image. Nothing
is stored - the same URL always produces the same image, so it can be
embedded directly in web pages, documents and reports.

## Requesting an image

The basic form is:

```
http://<host>:<port>/barcode?value=<data>&format=<format>
```

Open that URL in a browser and the barcode is displayed. Save it, or use it
as the `src` of an `<img>` tag.

```
http://localhost:8000/barcode?value=EPICS-0001&format=code128
```

If `format` is omitted, Code 128 is used.

### URL-encode the value

Characters such as spaces, `&`, `+`, `#`, `%` and `/` must be percent-encoded
in the query string or the request will be misread:

| Character | Encode as |
|---|---|
| space | `%20` |
| `&` | `%26` |
| `+` | `%2B` |
| `#` | `%23` |
| `%` | `%25` |
| `/` | `%2F` |

Example: encoding `A&B 100%` as Code 128:

```
/barcode?value=A%26B%20100%25&format=code128
```

Brackets `(` `)` used in GS1 notation do not need encoding.

## Choosing a format

| Use case | Format | Example value |
|---|---|---|
| General-purpose IDs, asset tags, order numbers | `code128` | `EPICS-0001` |
| Older scanners / uppercase-only environments | `code39` | `EPICS 0001` |
| Retail product (GTIN-13) | `ean13` | `590123412345` (12 digits - check digit added) |
| Small retail packaging (GTIN-8) | `ean8` | `9638507` |
| North American retail (GTIN-12) | `upca` | `03600029145` |
| Cartons / ITF-14 | `itf` | `12345678901231` |
| Logistics labels with GS1 application identifiers | `gs1-128` | `(01)09501101530003(17)261231(10)LOT42` |
| URLs, long text, mobile scanning | `qr` | `https://example.com/item/42` |
| Very small labels, direct part marking | `datamatrix` | `EPICS-0001` |
| Documents, IDs, shipping (stacked 2D) | `pdf417` | `EPICS-0001` |

Format names are case-insensitive and several aliases are accepted (`qrcode`,
`upc`, `gs1`, `ean`, ...). `GET /formats` lists every format with its rules.

### Value rules per format

- **Code 128**: any printable ASCII text.
- **Code 39**: uppercase `A-Z`, digits, space and `- . $ / + %`. Lowercase is
  rejected rather than silently converted.
- **EAN-13 / EAN-8 / UPC-A**: digits only. Supply the number *without* its
  check digit (12 / 7 / 11 digits) and the service computes it, or *with* the
  check digit (13 / 8 / 12 digits) and the service verifies it. A wrong check
  digit is an error, not silently corrected.
- **ITF**: an even number of digits. For ITF-14 supply all 14 digits.
- **GS1-128**: each element as `(AI)value`. Fixed-length AIs (01, 17, ...) must
  have exactly the right length; GTIN/SSCC check digits are verified.
- **QR**: any text including Unicode.
- **Data Matrix**: ASCII text only.
- **PDF417**: any text.

## Controlling the image

| Parameter | Effect | Typical values |
|---|---|---|
| `scale` | Pixels per narrow bar (linear) or per cell (QR / Data Matrix / PDF417). Doubles the image width when doubled. | 2-4 for screen, 4-8 for print, 8+ for QR on screen |
| `height` | Bar height in pixels (linear only) | 50-200 |
| `text` | `false` hides the printed value under linear barcodes | `true` / `false` |

Examples:

```
/barcode?value=EPICS-0001&format=code128&scale=2&height=60      small, for tables
/barcode?value=EPICS-0001&format=code128&scale=6&height=200     large, for printing
/barcode?value=EPICS-0001&format=code128&text=false             bars only
/barcode?value=https://example.com&format=qr&scale=12           big QR code
```

Guidance:

- For printing, choose `scale` so that the narrow bar is at least 0.25 mm at
  the printer resolution (e.g. `scale=3` at 300 dpi = 0.25 mm).
- PDF417 should use `scale` of 2 or more; at `scale=1` symbols with few rows
  become too small for many readers.
- Keep the white margin (quiet zone) the service adds around the symbol; do
  not crop it.
- Matrix symbologies ignore `height` and `text`.

## Understanding errors

When a request cannot be fulfilled the service returns an HTTP 400 status and
a small JSON document instead of an image. A browser shows the JSON; an
`<img>` tag shows a broken-image icon. The `message` explains the problem in
plain language:

| Message fragment | Meaning | Fix |
|---|---|---|
| `Missing required parameter 'value'` | No data supplied | Add `value=` |
| `Unsupported barcode format 'xyz'` | Format name not recognised | Use a name from `/formats` |
| `EAN-13 requires 12 digits ...` | Wrong length or non-digits | Check the number |
| `... check digit is invalid` | The last digit does not match the rest | Correct the digit or omit it |
| `Code 39 values may contain only uppercase ...` | Lowercase or unsupported character | Convert to uppercase / use Code 128 |
| `GS1 AI (17) ... must be exactly 6 characters` | Fixed-length AI wrong size | Use YYMMDD |
| `GS1 AI (01) GTIN has an invalid check digit` | GTIN typo | Correct the GTIN |
| `Value is too long to encode as ...` | Exceeds the symbology's capacity | Shorten the data or use QR / PDF417 |
| `scale must be between 1 and 20` | Out of range | Pick a value in range |
| `The requested image would be ... exceeding the limit` | Too many pixels | Reduce `scale` or `height` |

Each error also includes a `request_id`; quote it when asking an administrator
to look at the logs.

## Practical examples

**Asset label in an HTML page**

```html
<img src="http://barcode.internal:8000/barcode?value=ASSET-00231&format=code128&scale=2&height=50"
     alt="ASSET-00231">
```

**Product barcode with verified check digit**

```
/barcode?value=4006381333931&format=ean13
```

**Shipping label GS1-128 (GTIN + expiry + lot)**

```
/barcode?value=(01)04006381333931(17)271231(10)LOT-2027-A&format=gs1-128&scale=2
```

**QR code linking to a record**

```
/barcode?value=https%3A%2F%2Fepics.example%2Frecords%2F42&format=qr&scale=6
```

**Download via command line**

```bash
curl -o label.png "http://localhost:8000/barcode?value=EPICS-0001&format=code128"
```

**Check what the service supports**

```
/formats      full description
/types        plain list of accepted identifiers
/docs         interactive API explorer
```
