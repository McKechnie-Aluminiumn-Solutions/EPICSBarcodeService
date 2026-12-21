# Integration Guide

The service is designed around a single idea: **a barcode is a URL**. Any
client that can fetch an image over HTTP can display a barcode without a
library, plug-in or font.

```
GET http://<host>:<port>/barcode?value=<data>&format=<format>[&scale=&height=&text=]
-> 200 image/png
```

Only `GET`/`HEAD` are needed. Responses are deterministic and carry
`Cache-Control: public, max-age=3600, immutable`, so browsers, proxies and
report engines may cache them freely.

Compatibility below was verified with browsers (via `<img>`), `curl`,
PowerShell `Invoke-WebRequest`, Python `urllib`/`httpx` and the pytest suite.
**No specific commercial reporting product was tested** during initialization;
the reporting section describes the generic mechanism those products use.

## Web pages (HTML)

```html
<img src="http://barcode.internal:8000/barcode?value=EPICS-0001&format=code128&scale=2&height=60"
     alt="EPICS-0001" width="308" height="86">
```

- Always URL-encode the value (`encodeURIComponent` in JavaScript).
- Use `alt` with the encoded value so the information is still available if
  the image fails to load.
- The response headers `X-Image-Width` / `X-Image-Height` (or a `HEAD`
  request) give the pixel size if you need to reserve layout space.
- For print stylesheets request a larger `scale` and let CSS scale the image
  *down*; never scale a barcode image up in the browser.

JavaScript example:

```js
const value = document.querySelector("#sku").value;
img.src = `http://barcode.internal:8000/barcode?value=${encodeURIComponent(value)}&format=code128`;
```

### Cross-origin fetches

Plain `<img>` tags are not subject to CORS. If a browser application needs to
`fetch()` the image bytes (e.g. to build a canvas or a download), set
`BARCODE_CORS_ORIGINS=https://app.example` on the service; the response then
includes `Access-Control-Allow-Origin`.

## Backend applications

Fetch the bytes and embed or store them as needed.

Python:

```python
import urllib.parse, urllib.request

def barcode_png(value: str, fmt: str = "code128", **opts) -> bytes:
    query = urllib.parse.urlencode({"value": value, "format": fmt, **opts})
    with urllib.request.urlopen(f"http://barcode.internal:8000/barcode?{query}", timeout=5) as r:
        return r.read()

png = barcode_png("EPICS-0001", scale=4, height=120)
```

C# / .NET:

```csharp
using var http = new HttpClient { BaseAddress = new Uri("http://barcode.internal:8000/") };
var url = $"barcode?value={Uri.EscapeDataString("EPICS-0001")}&format=code128&scale=4";
byte[] png = await http.GetByteArrayAsync(url);
```

PowerShell:

```powershell
Invoke-WebRequest "http://barcode.internal:8000/barcode?value=EPICS-0001&format=code128" -OutFile label.png
```

Handle non-200 responses by reading the JSON body: `error.code` is stable and
suitable for branching, `error.message` is suitable for showing to users.

### Base64 / JSON

Systems that cannot handle binary responses can use the legacy route:

```
GET /generate?data=EPICS-0001&type=code128&output_format=base64
-> {"image": "<base64>", "media_type": "image/png", "width": 462, "height": 126, "format": "code128"}
```

## Reporting systems

Most report designers (SQL Server Reporting Services / Power BI paginated
reports, Crystal Reports, JasperReports, Telerik, DevExpress, Stimulsoft,
Excel/Word templates with linked pictures, etc.) support an **external image**
whose source is an expression that evaluates to a URL. Point that expression
at this service:

```
="http://barcode.internal:8000/barcode?value=" & Fields!ItemCode.Value & "&format=code128&scale=4&height=120"
```

Guidelines that apply across products:

1. **Encode the value in the expression.** Use the designer's URL-encoding
   function if the field may contain spaces or symbols (e.g. SSRS:
   `System.Web.HttpUtility.UrlEncode(Fields!ItemCode.Value)` or
   `Uri.EscapeDataString`).
2. **Set the image sizing mode to "Fit proportional" / "Keep aspect ratio"**
   and request a `scale` that is at least as large as the printed size needs
   so the engine shrinks rather than enlarges.
3. **Use `text=false`** when the report prints the value separately.
4. **Allow the report server to reach the service.** Report servers render
   server-side, so the service must be reachable from the report server, not
   (only) from the designer's workstation.
5. **Caching**: engines usually fetch each distinct URL once per render; the
   service's `Cache-Control` header also allows intermediate proxies to cache.
6. **Failures**: a 400 response makes the engine show a broken image. Validate
   data (e.g. GTIN check digits) upstream, or use Code 128 for free-form
   values.

A `HEAD` request is supported for designers that probe the URL before
rendering.

## Other HTTP clients

```bash
curl -fsS -o out.png "http://localhost:8000/barcode?value=EPICS-0001&format=qr&scale=8"
wget -qO out.png     "http://localhost:8000/barcode?value=EPICS-0001&format=code39"
```

`curl -f` makes curl exit non-zero on 4xx/5xx so scripts can detect bad
input.

## Migrating from the experimental service

| Experimental URL | Works unchanged? | Notes |
|---|---|---|
| `/generate?data=X&type=code128` | Yes | |
| `/generate?data=X&barcode_type=ean13&width=300&height=100` | Yes | `width` becomes `scale=round(width/100)` |
| `/generate?...&output_format=base64` | Yes | Extra JSON fields added |
| `/generate?data=X&type=unknown` | **No** - returns 400 | Previously rendered Code 128 silently |
| `/types` | Yes | Longer list |
| `/health` | Shape changed | Now `{"status": "ok", ...}` |
| `/generate_async`, `/cache/*`, `/` dashboard | Removed | Not part of the production service |

New integrations should use `/barcode` with `value`/`format`.

## Operational contract for integrators

- Service is **read-only**: no request mutates state.
- Limits (defaults): value <= 1024 characters, `scale` 1-20, `height`
  10-1000 px, image <= 25 million pixels. Administrators may change these via
  environment variables; `/formats` and error messages reflect the active
  values.
- No authentication. Deploy inside the trusted network or behind a reverse
  proxy that adds it. See the deployment guide.
- Send `X-Request-ID` to correlate your logs with the service logs.
