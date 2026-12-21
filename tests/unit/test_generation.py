"""Barcode generation tests: image validity, symbology coverage, decodability, limits."""

from __future__ import annotations

import pytest

from barcode_service.barcodes import FORMATS, format_names, generate_barcode, resolve_format
from barcode_service.errors import (
    ImageTooLargeError,
    InvalidOptionError,
    InvalidValueError,
    UnsupportedFormatError,
    ValueTooLongError,
)
from tests.conftest import open_png, make_settings

SETTINGS = make_settings()

# (format, input value, expected decoded text, expected decoder format names)
DECODE_CASES = [
    ("code128", "Hello-123", "Hello-123", {"Code128"}),
    ("code128", "ABC 123 xyz !@#$%^&*()", "ABC 123 xyz !@#$%^&*()", {"Code128"}),
    ("code39", "ABC-123 +$/%.", "ABC-123 +$/%.", {"Code39"}),
    ("ean13", "590123412345", "5901234123457", {"EAN13"}),
    ("ean13", "5901234123457", "5901234123457", {"EAN13"}),
    ("ean8", "9638507", "96385074", {"EAN8"}),
    ("upca", "03600029145", "036000291452", {"UPCA", "EAN13"}),
    ("itf", "12345678901231", "12345678901231", {"ITF"}),
    ("gs1-128", "(01)09501101530003(17)261231(10)ABC123", "(01)09501101530003(17)261231(10)ABC123", {"Code128"}),
    ("gs1-128", "(10)LOT-7(21)SER99", "(10)LOT-7(21)SER99", {"Code128"}),
    ("qr", "https://example.com/path?q=1&r=äö", "https://example.com/path?q=1&r=äö", {"QRCode"}),
    ("datamatrix", "DM-Test-42", "DM-Test-42", {"DataMatrix"}),
    ("pdf417", "PDF417 test value with some length", "PDF417 test value with some length", {"PDF417"}),
    ("pdf417", "a", "a", {"PDF417"}),
]


@pytest.mark.parametrize("format_name", format_names())
def test_every_format_renders_valid_png(format_name: str) -> None:
    sample = {
        "code128": "SAMPLE-1",
        "code39": "SAMPLE 1",
        "ean13": "400638133393",
        "ean8": "1234567",
        "upca": "01234567890",
        "itf": "0123456789",
        "gs1-128": "(01)04006381333931(10)LOT1",
        "qr": "sample",
        "datamatrix": "sample",
        "pdf417": "sample",
    }[format_name]
    image = generate_barcode(sample, format_name, SETTINGS)
    assert image.media_type == "image/png"
    assert image.format == format_name
    png = open_png(image.data)
    assert png.size == (image.width, image.height)
    assert image.width > 0 and image.height > 0


@pytest.mark.parametrize(("format_name", "value", "expected_text", "expected_formats"), DECODE_CASES)
def test_generated_images_decode_to_input(decoder, format_name, value, expected_text, expected_formats) -> None:
    image = generate_barcode(value, format_name, SETTINGS)
    decoded = decoder.decode_one(image.data)
    assert decoded.format in expected_formats
    if format_name == "upca" and decoded.format == "EAN13":
        assert decoded.text == "0" + expected_text
    else:
        assert decoded.text == expected_text


@pytest.mark.parametrize("scale", [1, 2, 5])
@pytest.mark.parametrize("format_name", ["code128", "ean13", "qr", "datamatrix"])
def test_decodes_at_various_scales(decoder, format_name: str, scale: int) -> None:
    value = "590123412345" if format_name == "ean13" else "SCALE"
    image = generate_barcode(value, format_name, SETTINGS, scale=scale)
    decoded = decoder.decode_one(image.data)
    assert decoded.text in (value, "5901234123457")


@pytest.mark.parametrize("scale", [2, 3, 5])
def test_pdf417_decodes_from_scale_two(decoder, scale: int) -> None:
    # At scale 1 a minimal (3-row) PDF417 is only ~13 px tall, below what the
    # reference decoder resolves; the service still renders it, but scale >= 2
    # is the documented minimum for reliable scanning.
    image = generate_barcode("SCALE", "pdf417", SETTINGS, scale=scale)
    assert decoder.decode_one(image.data).text == "SCALE"


def test_linear_width_is_exact_multiple_of_scale() -> None:
    small = generate_barcode("WIDTH", "code128", SETTINGS, scale=1)
    big = generate_barcode("WIDTH", "code128", SETTINGS, scale=4)
    assert big.width == small.width * 4


def test_height_is_the_delivered_image_height() -> None:
    short = generate_barcode("TXT", "code128", SETTINGS, height=40)
    tall = generate_barcode("TXT", "code128", SETTINGS, height=200)
    assert (short.height, tall.height) == (40, 200)

    with_text = generate_barcode("TXT", "code128", SETTINGS, show_text=True)
    without_text = generate_barcode("TXT", "code128", SETTINGS, show_text=False)
    assert with_text.height == without_text.height == SETTINGS.default_height
    assert with_text.width == without_text.width

    # Matrix symbologies ignore text and keep their natural size without a height.
    qr_a = generate_barcode("TXT", "qr", SETTINGS, show_text=True)
    qr_b = generate_barcode("TXT", "qr", SETTINGS, show_text=False)
    assert (qr_a.width, qr_a.height) == (qr_b.width, qr_b.height)


def test_matrix_images_are_square_or_pdf417_wide() -> None:
    qr = generate_barcode("square", "qr", SETTINGS)
    dm = generate_barcode("square", "datamatrix", SETTINGS)
    pdf = generate_barcode("wide", "pdf417", SETTINGS)
    assert qr.width == qr.height
    assert dm.width == dm.height
    assert pdf.width > pdf.height


@pytest.mark.parametrize(
    ("format_name", "value", "fragment"),
    [
        ("code128", "café", "printable ASCII"),
        ("code39", "abc", "uppercase"),
        ("code39", "A*B", "uppercase"),
        ("ean13", "12345", "EAN-13 requires 12 digits"),
        ("ean13", "5901234123450", "check digit is invalid"),
        ("ean13", "59012341234X", "EAN-13 requires 12 digits"),
        ("ean8", "123456", "EAN-8 requires 7 digits"),
        ("ean8", "96385070", "check digit is invalid"),
        ("upca", "1234567890", "UPC-A requires 11 digits"),
        ("upca", "036000291450", "check digit is invalid"),
        ("itf", "123", "even number of digits"),
        ("itf", "12A4", "digits only"),
        ("gs1-128", "0109501101530003", "bracket notation"),
        ("gs1-128", "(01)0950110153000", "exactly 14 characters"),
        ("gs1-128", "(01)09501101530004", "invalid check digit"),
        ("gs1-128", "(17)26123", "exactly 6 characters"),
        ("gs1-128", "(17)26123A", "must be numeric"),
        ("gs1-128", "(10)" + "L" * 21, "at most 20 characters"),
        ("gs1-128", "(10)", "has no value"),
        ("gs1-128", "(10)A(10)B", "more than once"),
        ("gs1-128", "(999)1", "Unsupported GS1 application identifier"),
        ("datamatrix", "äöü", "ASCII characters only"),
        ("qr", "x" * 4000, "too long to encode as a QR Code"),
        ("pdf417", "x" * 3000, "too long to encode as PDF417"),
        ("datamatrix", "x" * 3000, "too long to encode as a Data Matrix"),
    ],
)
def test_invalid_values_are_rejected(format_name: str, value: str, fragment: str) -> None:
    settings = make_settings(max_value_length=8192)
    with pytest.raises(InvalidValueError) as excinfo:
        generate_barcode(value, format_name, settings)
    assert fragment in excinfo.value.message


def test_empty_value_rejected() -> None:
    with pytest.raises(InvalidValueError):
        generate_barcode("", "code128", SETTINGS)


def test_value_length_limit() -> None:
    settings = make_settings(max_value_length=10)
    generate_barcode("0123456789", "code128", settings)
    with pytest.raises(ValueTooLongError):
        generate_barcode("01234567890", "code128", settings)


def test_unsupported_format() -> None:
    with pytest.raises(UnsupportedFormatError) as excinfo:
        generate_barcode("x", "code93", SETTINGS)
    assert "code93" in excinfo.value.message
    assert "code128" in excinfo.value.message


@pytest.mark.parametrize("alias,expected", [("GS1", "gs1-128"), ("QRCode", "qr"), ("upc", "upca"), ("EAN", "ean13"), ("Data_Matrix", "datamatrix"), (" code-128 ", "code128")])
def test_format_aliases_resolve_case_insensitively(alias: str, expected: str) -> None:
    assert resolve_format(alias).name == expected


def test_registry_has_no_duplicate_identifiers() -> None:
    identifiers = [spec.name for spec in FORMATS] + [alias for spec in FORMATS for alias in spec.aliases]
    assert len(identifiers) == len(set(identifiers))


@pytest.mark.parametrize(
    "kwargs",
    [{"scale": 0}, {"scale": 21}, {"height": 9}, {"height": 1001}],
)
def test_option_boundaries(kwargs: dict[str, int]) -> None:
    with pytest.raises(InvalidOptionError):
        generate_barcode("x", "code128", SETTINGS, **kwargs)


def test_option_boundaries_inclusive() -> None:
    generate_barcode("x", "code128", SETTINGS, scale=1, height=14, show_text=False)
    generate_barcode("x", "code128", SETTINGS, scale=20, height=1000)


def test_pixel_budget_enforced_before_rendering() -> None:
    settings = make_settings(max_image_pixels=10_000)
    generate_barcode("x", "code128", settings, scale=1, height=14, show_text=False)
    with pytest.raises(ImageTooLargeError) as excinfo:
        generate_barcode("x" * 50, "code128", settings, scale=20, height=1000)
    assert "exceeding the limit" in excinfo.value.message
