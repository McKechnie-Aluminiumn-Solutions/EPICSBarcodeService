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
| `width` | **Exact width of the delivered image in pixels**, quiet zones included. Leave it out and the width follows from the data. | 150-600 |
| `height` | **Exact height of the delivered image in pixels** - margins, bars and the text line all fit inside it. Linear default 100; QR / Data Matrix / PDF417 use their natural size unless you give one. | 50-200 |
| `text` | `false` hides the printed value under linear barcodes (the bars then use that space; the image height does not change) | `true` / `false` |

Examples:

```
/barcode?value=EPICS-0001&format=code128&scale=2&height=60      exactly 60 px tall, for tables
/barcode?value=EPICS-0001&format=code128&scale=6&height=200     exactly 200 px tall, for printing
/barcode?value=EPICS-0001&format=code128&text=false             bars only, still 100 px tall
/barcode?value=123456789&format=code128&width=300               exactly 300 px wide (100 px tall)
/barcode?value=123456789&format=code128&width=300&height=50     exactly 300 x 50 px
/barcode?value=https://example.com&format=qr&height=120         120 x 120 QR code
/barcode?value=https://example.com&format=qr&width=150          150 x 150 QR code
/barcode?value=https://example.com&format=qr&width=600&height=200   600 x 200 canvas, QR centred (not stretched)
/barcode?value=https://example.com&format=qr&scale=12           big QR code at its natural size
```

What you get:

- `height=50` returns an image that is 50 pixels tall, `width=300` returns
  one that is 300 pixels wide - not approximately, exactly. Give one, both
  or neither; the same applies to every format.
- When you give a `width` and no `scale`, the service uses the largest
  whole-pixel bar width that fits and centres the barcode, leaving the spare
  columns white. The bars never become fractional pixels and the quiet zones
  are never trimmed.
- When you give no `width`, it is worked out from the data so that bars stay
  crisp; it is reported in the `X-Image-Width` response header.
- For QR and Data Matrix, giving just one dimension produces a square image
  of that size with the symbol centred. Giving both produces that rectangle
  with the square symbol centred inside - it is never stretched. For PDF417
  the unspecified dimension follows from the chosen cell size.
- If you also give `scale`, it is kept as-is and the symbol is centred in
  the requested size (or rejected if it does not fit).

Guidance:

- For printing, choose `scale` so that the narrow bar is at least 0.25 mm at
  the printer resolution (e.g. `scale=3` at 300 dpi = 0.25 mm).
- PDF417 should use `scale` of 2 or more; at `scale=1` symbols with few rows
  become too small for many readers.
- Keep the white margin (quiet zone) the service adds around the symbol; do
  not crop it. Do not stretch the image in the consuming application - ask
  for the size you need instead.
- Very small heights are refused when the barcode would no longer be
  readable: with the defaults a linear barcode needs at least 28 px with
  text or 16 px without; a QR code needs its module count plus 8 (29 px for
  the smallest symbol). The error tells you the minimum for your request.
- Matrix symbologies ignore `text`.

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
| `height=20 is too small ... needs at least 28 pixels` | Image too short for a readable barcode | Use at least the stated height, or `text=false` for linear codes |
| `width=100 is too small ... needs at least 121 pixels` | Image too narrow for the data at a whole-pixel bar width | Use at least the stated width, shorten the data, or omit `scale` so the service can pick a smaller one |
| `width must be between 1 and 10000` | Zero, negative or oversized width | Pick a value in range |
| `The requested image would be ... exceeding the limit` | Too many pixels | Reduce `scale`, `width` or `height` |

Each error also includes a `request_id`; quote it when asking an administrator
to look at the logs.

## Practical examples

**Asset label in an HTML page, fixed 300 x 50 cell**

```html
<img src="http://barcode.internal:8000/barcode?value=ASSET-00231&format=code128&width=300&height=50"
     alt="ASSET-00231" width="300" height="50">
```

**Asset label in an HTML page (natural width)**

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
/diagnostics  read-only service diagnostics
```

## Diagnostics screen

Open `http://<host>:<port>/diagnostics` (for the Compose deployment,
`http://<host>:8099/diagnostics`). The page is read-only: it shows what the
service has been doing since it started and offers no controls that change
anything. The top bar links to **Diagnostics**, the interactive **API docs**
and the **Service info** descriptor.

### Summary cards

| Card | Meaning |
|---|---|
| Uptime | Time since this service process started (and the start time). Resets when the service restarts. |
| Total requests | Barcode workload requests handled since start (see "what is counted" below). |
| Successful | Requests that ended with HTTP status below 400. |
| Failed | Requests that ended with HTTP status 400 or higher (e.g. invalid values, unknown formats, unknown URLs) or crashed. |
| Servicing rate | Requests per second over the last 60 seconds; the lifetime average is shown underneath. |

### Request load graph

A bar per 5-minute slot for the last 24 hours, green for successful and red
for failed requests, labelled in **your local time** (the data is kept in
UTC). A dashed blue line marks when the service process started; slots before
it are empty because nothing was recorded then. Hover a bar for the exact
counts. When nothing has been requested in the window the panel says so.

### Recent transactions

The newest requests first, up to the retained number configured by the
administrator (default 100; the caption shows "showing N of M retained").
Columns:

- **Time (local)** - when the request completed.
- **Call** - method and path, e.g. `GET /barcode`. Query values (the encoded
  data) are deliberately not shown or stored.
- **Caller** - the client IP address and how it was determined: `direct`
  (the connecting address), `via proxy` (supplied by a trusted reverse proxy)
  or `unknown`. There is no login, so no user names appear. Behind NAT or an
  untrusted proxy many users can share one address.
- **Status / Outcome** - HTTP status and success/failed.
- **Duration** - server processing time in milliseconds.
- **Details** - format and image size for successful images, or the error
  code (`invalid_value`, `dimensions_too_small`, `unsupported_format`, ...)
  for failures.

### Auto-refresh

The **Auto-refresh** dropdown offers **30 seconds, 1 minute, 5 minutes and
10 minutes**; it starts at **1 minute**. Data is fetched when the page opens
and then at the chosen interval; changing the choice simply reschedules the
next refresh. A refresh never starts while the previous one is still running.
The badge next to the dropdown shows **Live** after a successful refresh,
**Stale** if a later refresh failed (the last good data stays on screen) or
**Unavailable** if nothing could be loaded; "Last successful refresh" shows
the time of the most recent good update. The page never reloads itself.

### What is counted

Only barcode workload is counted: `/barcode`, `/generate`, `/formats`,
`/types`, the service descriptor and requests for unknown URLs. Health
probes, the API documentation and the diagnostics page and API itself are
excluded, so watching the dashboard does not inflate the numbers. Figures are
for the running process only and start from zero after each restart.
