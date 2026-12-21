"""Exact image dimension guarantees (BS-003).

Three properties are checked separately so failures are attributable:
  1. image generation succeeds and yields a valid PNG;
  2. the delivered image height equals the requested height exactly;
  3. the image still decodes to the input value (readability).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from barcode_service.barcodes import format_names, generate_barcode
from barcode_service.barcodes.linear import MIN_BAR_HEIGHT, minimum_height
from barcode_service.errors import DimensionsTooSmallError
from tests.conftest import make_settings, open_png

SETTINGS = make_settings()

# Representative valid value per format and the text an independent decoder returns.
SAMPLES: dict[str, tuple[str, str]] = {
    "code128": ("123456789", "123456789"),
    "code39": ("EPICS-0001", "EPICS-0001"),
    "ean13": ("590123412345", "5901234123457"),
    "ean8": ("9638507", "96385074"),
    "upca": ("03600029145", "036000291452"),
    "itf": ("12345678901231", "12345678901231"),
    "gs1-128": ("(01)09501101530003(17)261231(10)LOT42", "(01)09501101530003(17)261231(10)LOT42"),
    "qr": ("https://example.com", "https://example.com"),
    "datamatrix": ("EPICS-0001", "EPICS-0001"),
    "pdf417": ("EPICS-0001", "EPICS-0001"),
}

REQUIRED_HEIGHTS = [50, 100, 200]


def test_samples_cover_every_registered_format() -> None:
    assert set(SAMPLES) == set(format_names())


def _decoded_matches(decoded_text: str, expected: str, format_name: str) -> bool:
    if format_name == "upca":
        return decoded_text in (expected, "0" + expected)
    return decoded_text == expected


@pytest.mark.parametrize("height", REQUIRED_HEIGHTS)
@pytest.mark.parametrize("format_name", sorted(SAMPLES))
def test_exact_height_all_formats(format_name: str, height: int) -> None:
    value, _ = SAMPLES[format_name]
    image = generate_barcode(value, format_name, SETTINGS, height=height)
    png = open_png(image.data)
    assert png.height == height, f"{format_name}: requested {height}, delivered {png.height}"
    assert image.height == height
    assert png.width == image.width > 0


@pytest.mark.parametrize("height", REQUIRED_HEIGHTS)
@pytest.mark.parametrize("format_name", sorted(SAMPLES))
def test_exact_height_images_remain_decodable(decoder, format_name: str, height: int) -> None:
    value, expected = SAMPLES[format_name]
    image = generate_barcode(value, format_name, SETTINGS, height=height)
    decoded = decoder.decode_one(image.data)
    assert _decoded_matches(decoded.text, expected, format_name), (
        f"{format_name} at height={height} decoded to {decoded.text!r}"
    )


@pytest.mark.parametrize("show_text", [True, False])
@pytest.mark.parametrize("height", [36, 50, 100, 200, 1000])
def test_linear_height_exact_with_and_without_text(decoder, height: int, show_text: bool) -> None:
    image = generate_barcode("TEXT-TOGGLE", "code128", SETTINGS, height=height, show_text=show_text)
    assert image.height == height
    assert decoder.decode_one(image.data).text == "TEXT-TOGGLE"


@pytest.mark.parametrize("scale", [1, 2, 3, 5, 8])
def test_linear_height_exact_across_scales(decoder, scale: int) -> None:
    image = generate_barcode("SCALE", "code128", SETTINGS, height=120, scale=scale)
    assert image.height == 120
    assert image.width == (len_modules("SCALE") + 20) * scale
    assert decoder.decode_one(image.data).text == "SCALE"


def len_modules(value: str) -> int:
    from barcode_service.barcodes.linear import encode_code128

    return encode_code128(value).module_width


def test_linear_default_height_is_exact() -> None:
    image = generate_barcode("DEFAULT", "code128", SETTINGS)
    assert image.height == SETTINGS.default_height == 100
    custom = make_settings(default_height=64)
    assert generate_barcode("DEFAULT", "code128", custom).height == 64


def test_matrix_without_height_keeps_natural_size() -> None:
    qr = generate_barcode("natural", "qr", SETTINGS)
    assert qr.width == qr.height == 232  # 21 modules + 2*4 quiet, scale 8
    pdf = generate_barcode("natural", "pdf417", SETTINGS)
    assert pdf.height == 39  # 3 rows * 3 + 2*2 quiet, scale 3


@pytest.mark.parametrize("format_name", ["qr", "datamatrix"])
def test_square_matrix_canvas_is_square_and_modules_stay_integer(decoder, format_name: str) -> None:
    value, expected = SAMPLES[format_name]
    for height in (37, 50, 99, 200):
        image = generate_barcode(value, format_name, SETTINGS, height=height)
        assert (image.width, image.height) == (height, height)
        png = open_png(image.data).convert("L")
        # Only pure black/white pixels: no resampling blur.
        assert set(png.get_flattened_data()) <= {0, 255}
        assert decoder.decode_one(image.data).text == expected


def test_pdf417_height_exact_with_natural_width(decoder) -> None:
    image = generate_barcode("EPICS-0001", "pdf417", SETTINGS, height=50)
    assert image.height == 50
    assert image.width == 525  # natural width at the default scale 3
    tall = generate_barcode("EPICS-0001", "pdf417", SETTINGS, height=100)
    assert tall.height == 100 and tall.width == 1225  # auto scale 7
    assert decoder.decode_one(tall.data).text == "EPICS-0001"


def test_matrix_explicit_scale_is_honoured_and_padded() -> None:
    image = generate_barcode("https://example.com", "qr", SETTINGS, height=300, scale=8)
    assert (image.width, image.height) == (300, 300)
    png = open_png(image.data).convert("L")
    # Symbol (264 px) is centred: 18 px white above and below.
    assert all(png.getpixel((150, y)) == 255 for y in range(0, 18))
    assert any(png.getpixel((x, 150)) == 0 for x in range(18, 282))


# ---------------------------------------------------------------------------
# Dimensions that cannot be satisfied
# ---------------------------------------------------------------------------


def test_linear_too_small_with_text_reports_minimum() -> None:
    minimum = minimum_height(scale=3, with_text=True)
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("x", "code128", SETTINGS, height=minimum - 1)
    assert excinfo.value.minimum == minimum
    assert str(minimum) in excinfo.value.message
    assert "text=false" in excinfo.value.message
    assert generate_barcode("x", "code128", SETTINGS, height=minimum).height == minimum


def test_linear_too_small_without_text_reports_minimum() -> None:
    minimum = minimum_height(scale=3, with_text=False)
    assert minimum == 2 * 3 + MIN_BAR_HEIGHT
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("x", "code128", SETTINGS, height=minimum - 1, show_text=False)
    assert excinfo.value.minimum == minimum
    assert generate_barcode("x", "code128", SETTINGS, height=minimum, show_text=False).height == minimum


def test_matrix_too_small_auto_scale_reports_minimum() -> None:
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("https://example.com", "qr", SETTINGS, height=20)
    assert excinfo.value.minimum == 33  # 25 modules + 8 quiet at scale 1
    assert "33" in excinfo.value.message
    assert generate_barcode("https://example.com", "qr", SETTINGS, height=33).height == 33


def test_matrix_too_small_explicit_scale_reports_both_minimums() -> None:
    with pytest.raises(DimensionsTooSmallError) as excinfo:
        generate_barcode("https://example.com", "qr", SETTINGS, height=50, scale=8)
    assert excinfo.value.minimum == 264
    assert "264" in excinfo.value.message and "33" in excinfo.value.message


def test_matrix_auto_scale_respects_max_scale() -> None:
    settings = make_settings(max_scale=2)
    image = generate_barcode("cap", "qr", settings, height=400)
    assert image.height == 400
    png = open_png(image.data).convert("L")
    dark_rows = [y for y in range(400) if any(png.getpixel((x, y)) == 0 for x in range(400))]
    # Symbol occupies (21+8)*2 = 58 px, centred, rather than filling the canvas.
    assert dark_rows[-1] - dark_rows[0] + 1 <= 58


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("height", REQUIRED_HEIGHTS)
def test_api_delivers_exact_height_and_headers(client: TestClient, decoder, height: int) -> None:
    response = client.get("/barcode", params={"value": "123456789", "format": "code128", "height": height})
    assert response.status_code == 200
    png = open_png(response.content)
    assert png.height == height
    assert response.headers["x-image-height"] == str(height)
    assert response.headers["x-image-width"] == str(png.width)
    assert decoder.decode_one(response.content).text == "123456789"


def test_api_missing_height_uses_default(client: TestClient) -> None:
    linear = open_png(client.get("/barcode", params={"value": "x", "format": "code128"}).content)
    assert linear.height == 100
    matrix = open_png(client.get("/barcode", params={"value": "x", "format": "qr"}).content)
    assert matrix.size == (232, 232)  # 21 modules + 8 quiet at scale 8


def test_api_dimensions_too_small_error_contract(client: TestClient) -> None:
    response = client.get("/barcode", params={"value": "x", "format": "qr", "height": 20})
    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "dimensions_too_small"
    assert body["param"] == "height"
    assert "29" in body["message"]  # 21 modules + 8 quiet at scale 1


def test_legacy_generate_height_is_image_height(client: TestClient, decoder) -> None:
    for height in REQUIRED_HEIGHTS:
        response = client.get("/generate", params={"data": "LEGACY", "type": "code128", "height": height})
        assert response.status_code == 200
        assert open_png(response.content).height == height
        assert decoder.decode_one(response.content).text == "LEGACY"
