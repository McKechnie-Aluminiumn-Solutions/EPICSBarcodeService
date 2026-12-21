"""Exact image width guarantees (BS-003.A) and their interaction with height (BS-003).

Each scenario separates: generation succeeds (valid PNG), exact dimensions
(zero tolerance), and independent decode of the payload.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from barcode_service.barcodes import FORMATS, generate_barcode
from barcode_service.barcodes.linear import natural_width
from barcode_service.errors import DimensionsTooSmallError, InvalidOptionError
from tests.conftest import make_settings, open_png
from tests.unit.test_dimensions import SAMPLES, _decoded_matches

SETTINGS = make_settings()

WIDTH_ONLY = [100, 300, 600]
BOTH = [(300, 50), (400, 100), (600, 200)]

# Formats whose sample value fits at width=100 at scale 1 (QR, Data Matrix, and
# EAN-8 whose 67 modules + 20 quiet = 87 px).
FITS_AT_100 = {"qr", "datamatrix", "ean8"}
# Formats whose sample value fits at width=300 (everything except PDF417, which
# needs 350 px at its minimum automatic scale of 2).
FITS_AT_300 = set(SAMPLES) - {"pdf417"}


def _expect_fit(format_name: str, width: int) -> bool:
    if width >= 600:
        return True
    if width == 300:
        return format_name in FITS_AT_300
    return format_name in FITS_AT_100


# ---------------------------------------------------------------------------
# Width only
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("width", WIDTH_ONLY)
@pytest.mark.parametrize("format_name", sorted(SAMPLES))
def test_width_only_exact_or_justified_error(decoder, format_name: str, width: int) -> None:
    value, expected = SAMPLES[format_name]
    if not _expect_fit(format_name, width):
        with pytest.raises(DimensionsTooSmallError) as excinfo:
            generate_barcode(value, format_name, SETTINGS, width=width)
        assert excinfo.value.param == "width"
        assert excinfo.value.minimum > width
        assert str(excinfo.value.minimum) in excinfo.value.message
        return
    image = generate_barcode(value, format_name, SETTINGS, width=width)
    png = open_png(image.data)
    assert png.width == width == image.width
    spec = next(s for s in FORMATS if s.name == format_name)
    if spec.kind == "linear":
        assert png.height == SETTINGS.default_height  # height default unchanged by width
    elif format_name in ("qr", "datamatrix"):
        assert png.height == width  # square symbol, square canvas
    decoded = decoder.decode_one(image.data)
    assert _decoded_matches(decoded.text, expected, format_name)


def test_width_only_linear_auto_scale_fills_and_centres() -> None:
    from barcode_service.barcodes.linear import encode_code128

    symbol = encode_code128("123456789")
    image = generate_barcode("123456789", "code128", SETTINGS, width=600)
    png = open_png(image.data).convert("L")
    # Largest scale with (modules + 20) * scale <= 600 is 4 -> 484 px symbol, 58 px white each side.
    assert natural_width(symbol, 4) == 484 and natural_width(symbol, 5) > 600
    assert all(png.getpixel((x, 10)) == 255 for x in range(0, 58))
    assert all(png.getpixel((x, 10)) == 255 for x in range(542, 600))
    assert any(png.getpixel((x, 10)) == 0 for x in range(58, 542))


def test_width_only_explicit_scale_is_kept_and_padded() -> None:
    image = generate_barcode("123456789", "code128", SETTINGS, width=400, scale=3)
    png = open_png(image.data).convert("L")
    assert png.size == (400, 100)
    # Symbol is 363 px wide at scale 3 -> 18 px padding on the left.
    assert all(png.getpixel((x, 10)) == 255 for x in range(0, 18))
    assert all(png.getpixel((x, 10)) == 255 for x in range(382, 400))


# ---------------------------------------------------------------------------
# Height only (BS-003 regression) and neither
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("height", [50, 100, 200])
def test_height_only_regression_bs003(decoder, height: int) -> None:
    linear = generate_barcode("123456789", "code128", SETTINGS, height=height)
    assert (linear.width, linear.height) == (363, height)  # width unchanged by BS-003.A
    qr = generate_barcode("https://example.com", "qr", SETTINGS, height=height)
    assert (qr.width, qr.height) == (height, height)
    assert decoder.decode_one(linear.data).text == "123456789"
    assert decoder.decode_one(qr.data).text == "https://example.com"


def test_neither_dimension_keeps_defaults() -> None:
    assert (lambda i: (i.width, i.height))(generate_barcode("123456789", "code128", SETTINGS)) == (363, 100)
    assert (lambda i: (i.width, i.height))(generate_barcode("https://example.com", "qr", SETTINGS)) == (264, 264)
    assert (lambda i: (i.width, i.height))(generate_barcode("EPICS-0001", "pdf417", SETTINGS)) == (525, 39)


# ---------------------------------------------------------------------------
# Both dimensions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("width", "height"), BOTH)
@pytest.mark.parametrize("format_name", sorted(SAMPLES))
def test_both_dimensions_exact(decoder, format_name: str, width: int, height: int) -> None:
    value, expected = SAMPLES[format_name]
    if format_name == "pdf417" and width == 300:
        with pytest.raises(DimensionsTooSmallError) as excinfo:
            generate_barcode(value, format_name, SETTINGS, width=width, height=height)
        assert excinfo.value.param == "width" and excinfo.value.minimum == 350
        return
    image = generate_barcode(value, format_name, SETTINGS, width=width, height=height)
    png = open_png(image.data)
    assert png.size == (width, height)
    assert (image.width, image.height) == (width, height)
    decoded = decoder.decode_one(image.data)
    assert _decoded_matches(decoded.text, expected, format_name)


def test_both_dimensions_matrix_is_centred_not_stretched() -> None:
    image = generate_barcode("https://example.com", "qr", SETTINGS, width=600, height=200)
    png = open_png(image.data).convert("L")
    assert png.size == (600, 200)
    assert set(png.get_flattened_data()) <= {0, 255}
    # 33 modules at scale 6 = 198 px square symbol centred: columns < 201 and > 399 are white.
    assert all(png.getpixel((x, 100)) == 255 for x in range(0, 201))
    assert all(png.getpixel((x, 100)) == 255 for x in range(399, 600))
    dark = [x for x in range(600) if png.getpixel((x, 100)) == 0]
    assert dark and dark[-1] - dark[0] < 198


def test_both_dimensions_auto_scale_respects_height_budget() -> None:
    # Width alone would allow scale 4 (484 px); height=20 without text needs
    # 2*4 + 10 = 18 px at scale 4 -> still fits.
    image = generate_barcode("123456789", "code128", SETTINGS, width=600, height=20, show_text=False)
    assert (image.width, image.height) == (600, 20)
    # height=17 cannot hold scale 4 (18 px) but can hold scale 3 (16 px).
    image = generate_barcode("123456789", "code128", SETTINGS, width=600, height=17, show_text=False)
    assert (image.width, image.height) == (600, 17)


# ---------------------------------------------------------------------------
# Invalid and infeasible widths
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("width", [0, -1, 10_001])
def test_width_out_of_range(width: int) -> None:
    with pytest.raises(InvalidOptionError) as excinfo:
        generate_barcode("x", "code128", SETTINGS, width=width)
    assert excinfo.value.param == "width"


def test_width_too_small_auto_reports_minimum_at_min_scale() -> None:
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("123456789", "code128", SETTINGS, width=100)
    assert excinfo.value.param == "width"
    assert excinfo.value.minimum == 121  # 101 modules + 20 quiet at scale 1
    assert "121" in excinfo.value.message
    assert generate_barcode("123456789", "code128", SETTINGS, width=121).width == 121


def test_width_too_small_explicit_scale_reports_both() -> None:
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("123456789", "code128", SETTINGS, width=100, scale=3)
    assert excinfo.value.minimum == 363
    assert "363" in excinfo.value.message and "121" in excinfo.value.message


def test_pdf417_auto_fit_never_picks_unreadable_scale_one() -> None:
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("EPICS-0001", "pdf417", SETTINGS, width=300)
    assert excinfo.value.minimum == 350  # natural 175 px at the minimum automatic scale 2
    # An explicit scale=1 remains the caller's choice (unchanged behaviour).
    assert generate_barcode("EPICS-0001", "pdf417", SETTINGS, width=300, scale=1).width == 300


def test_width_max_is_configurable() -> None:
    settings = make_settings(max_width=500)
    assert generate_barcode("x", "code128", settings, width=500).width == 500
    with pytest.raises(InvalidOptionError):
        generate_barcode("x", "code128", settings, width=501)


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("width", "height"), BOTH)
def test_api_both_dimensions(client: TestClient, decoder, width: int, height: int) -> None:
    response = client.get("/barcode", params={"value": "123456789", "format": "code128", "width": width, "height": height})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert open_png(response.content).size == (width, height)
    assert response.headers["x-image-width"] == str(width)
    assert response.headers["x-image-height"] == str(height)
    assert decoder.decode_one(response.content).text == "123456789"


@pytest.mark.parametrize("width", WIDTH_ONLY)
def test_api_width_only(client: TestClient, width: int) -> None:
    response = client.get("/barcode", params={"value": "https://example.com", "format": "qr", "width": width})
    assert response.status_code == 200
    assert open_png(response.content).size == (width, width)


@pytest.mark.parametrize(
    ("raw", "code"),
    [("0", "invalid_parameter"), ("-5", "invalid_parameter"), ("50.5", "invalid_parameter"),
     ("abc", "invalid_parameter"), ("", "invalid_parameter"), ("99999", "invalid_parameter"),
     ("100", "dimensions_too_small")],
)
def test_api_invalid_widths(client: TestClient, raw: str, code: str) -> None:
    response = client.get("/barcode", params={"value": "123456789", "format": "code128", "width": raw})
    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == code
    assert body["param"] == "width"
    assert body["message"]


def test_api_legacy_generate_width_remains_scale_hint(client: TestClient) -> None:
    # /generate?width= predates BS-003.A and maps to scale=round(width/100); it is
    # deliberately NOT an exact width.
    response = client.get("/generate", params={"data": "123456789", "type": "code128", "width": 300})
    assert open_png(response.content).size == (363, 100)


def test_api_head_reports_dimensions_without_body(client: TestClient) -> None:
    response = client.head("/barcode", params={"value": "123456789", "width": 300, "height": 50})
    assert response.status_code == 200
    assert response.headers["x-image-width"] == "300"
    assert response.headers["x-image-height"] == "50"
    assert response.content == b""
