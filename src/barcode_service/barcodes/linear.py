"""Linear (1D) symbology encoding via python-barcode and pixel-exact rasterisation.

python-barcode is used only to compute module patterns and check digits. The
bitmap is drawn here so that every module is an exact integer number of pixels
(python-barcode's own ImageWriter works in millimetres and suffers from
floating-point drift at small module widths).
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import barcode as python_barcode
from barcode.errors import BarcodeError as PythonBarcodeError
from PIL import Image, ImageDraw, ImageFont

from ..errors import InvalidValueError
from .gs1 import parse_gs1
from .models import EncodedSymbol, RenderOptions

QUIET_ZONE_MODULES = 10
_MIN_FONT_SIZE = 7


def _pattern(cls_name: str, value: str, **kwargs: object) -> tuple[str, str]:
    cls = python_barcode.get_barcode_class(cls_name)
    try:
        symbol = cls(value, **kwargs)
        pattern = symbol.build()[0]
    except (PythonBarcodeError, ValueError, IndexError) as exc:
        raise InvalidValueError(f"Value cannot be encoded: {exc}") from exc
    return pattern, symbol.get_fullcode()


def encode_code128(value: str) -> EncodedSymbol:
    pattern, text = _pattern("code128", value)
    return EncodedSymbol(pattern, text, "linear")


def encode_code39(value: str) -> EncodedSymbol:
    pattern, text = _pattern("code39", value, add_checksum=False)
    return EncodedSymbol(pattern, text, "linear")


def encode_ean13(value: str) -> EncodedSymbol:
    pattern, text = _pattern("ean13", value)
    return EncodedSymbol(pattern, text, "linear")


def encode_ean8(value: str) -> EncodedSymbol:
    pattern, text = _pattern("ean8", value)
    return EncodedSymbol(pattern, text, "linear")


def encode_upca(value: str) -> EncodedSymbol:
    pattern, text = _pattern("upca", value)
    return EncodedSymbol(pattern, text, "linear")


def encode_itf(value: str) -> EncodedSymbol:
    pattern, text = _pattern("itf", value)
    return EncodedSymbol(pattern, text, "linear")


def encode_gs1_128(value: str) -> EncodedSymbol:
    data = parse_gs1(value)
    # Gs1_128 prepends the leading FNC1 itself.
    pattern, _ = _pattern("gs1_128", data.code128_payload)
    return EncodedSymbol(pattern, data.human_readable, "linear")


@lru_cache(maxsize=64)
def _font(size: int) -> ImageFont.FreeTypeFont:
    font_file = resources.files("barcode").joinpath("fonts/DejaVuSansMono.ttf")
    with resources.as_file(font_file) as path:
        return ImageFont.truetype(str(path), size)


def _fit_font(text: str, max_width: int, preferred: int) -> ImageFont.FreeTypeFont | None:
    size = preferred
    while size >= _MIN_FONT_SIZE:
        font = _font(size)
        if font.getlength(text) <= max_width:
            return font
        size -= 1
    return None


def linear_dimensions(symbol: EncodedSymbol, options: RenderOptions) -> tuple[int, int]:
    """Conservative pixel size estimate used for resource limits before drawing."""
    scale = options.scale
    width = (symbol.module_width + 2 * QUIET_ZONE_MODULES) * scale
    text_height = (preferred_font_size(scale) * 2 + 2 * scale) if options.show_text and symbol.text else 0
    return width, options.height + 2 * _vertical_margin(scale) + text_height


def preferred_font_size(scale: int) -> int:
    return max(_MIN_FONT_SIZE + 1, 4 * scale + 2)


def _vertical_margin(scale: int) -> int:
    return max(2, scale)


def render_linear(symbol: EncodedSymbol, options: RenderOptions) -> Image.Image:
    assert isinstance(symbol.pattern, str)
    scale = options.scale
    quiet = QUIET_ZONE_MODULES * scale
    margin = _vertical_margin(scale)
    bar_width = symbol.module_width * scale
    width = bar_width + 2 * quiet

    text = symbol.text if options.show_text else None
    font = _fit_font(text, bar_width, preferred_font_size(scale)) if text else None
    text_block = 0
    if font is not None:
        ascent, descent = font.getmetrics()
        text_block = scale + ascent + descent

    height = margin + options.height + text_block + margin
    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)

    x = quiet
    bar_top = margin
    bar_bottom = margin + options.height - 1
    run_start = None
    for index, module in enumerate(symbol.pattern + "0"):
        if module == "1" and run_start is None:
            run_start = index
        elif module != "1" and run_start is not None:
            draw.rectangle(
                [x + run_start * scale, bar_top, x + index * scale - 1, bar_bottom], fill=0
            )
            run_start = None

    if font is not None and text:
        text_width = font.getlength(text)
        draw.text(((width - text_width) / 2, bar_bottom + 1 + scale), text, font=font, fill=0)

    return image
