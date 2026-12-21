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

from ..errors import DimensionsTooSmallError, InvalidValueError
from .gs1 import parse_gs1
from .models import EncodedSymbol, RenderOptions

QUIET_ZONE_MODULES = 10
MIN_BAR_HEIGHT = 10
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


def _text_block_height(font: ImageFont.FreeTypeFont, scale: int) -> int:
    ascent, descent = font.getmetrics()
    return scale + ascent + descent


def _fit_font(
    text: str, max_width: int, max_block_height: int, preferred: int, scale: int
) -> ImageFont.FreeTypeFont | None:
    """Largest font (<= preferred) whose text fits the bar width and the height budget."""
    size = preferred
    while size >= _MIN_FONT_SIZE:
        font = _font(size)
        if font.getlength(text) <= max_width and _text_block_height(font, scale) <= max_block_height:
            return font
        size -= 1
    return None


def preferred_font_size(scale: int) -> int:
    return max(_MIN_FONT_SIZE + 1, 4 * scale + 2)


def _vertical_margin(scale: int) -> int:
    return max(2, scale)


def minimum_height(scale: int, with_text: bool) -> int:
    """Smallest image height that still holds readable bars (and text if enabled)."""
    base = 2 * _vertical_margin(scale) + MIN_BAR_HEIGHT
    if not with_text:
        return base
    return base + _text_block_height(_font(_MIN_FONT_SIZE), scale)


def natural_width(symbol: EncodedSymbol, scale: int) -> int:
    """Width of the symbol with its quiet zones at ``scale`` pixels per module."""
    return (symbol.module_width + 2 * QUIET_ZONE_MODULES) * scale


def linear_dimensions(symbol: EncodedSymbol, options: RenderOptions) -> tuple[int, int]:
    """Exact output size: width as requested (or natural), height as requested."""
    assert options.height is not None
    width = options.width if options.width is not None else natural_width(symbol, options.scale)
    return width, options.height


def render_linear(symbol: EncodedSymbol, options: RenderOptions) -> Image.Image:
    """Draw the symbol on a canvas of exactly the requested size.

    Layout from top to bottom: vertical margin, bars, optional text block,
    vertical margin. The bars take all height not needed by the other parts,
    so the delivered image height always equals the requested height. When a
    width is requested the symbol (with its quiet zones) is centred and the
    remaining columns are white; it must already have been verified to fit.
    """
    assert isinstance(symbol.pattern, str)
    assert options.height is not None
    scale = options.scale
    height = options.height
    quiet = QUIET_ZONE_MODULES * scale
    margin = _vertical_margin(scale)
    bar_width = symbol.module_width * scale
    symbol_width = bar_width + 2 * quiet
    width, _ = linear_dimensions(symbol, options)
    if width < symbol_width:
        raise DimensionsTooSmallError(
            f"width={width} is too small for a {scale}px-module barcode; "
            f"the minimum is {symbol_width} pixels including quiet zones.",
            minimum=symbol_width,
            param="width",
        )

    text = symbol.text if options.show_text else None
    font = None
    text_block = 0
    if text:
        budget = height - 2 * margin - MIN_BAR_HEIGHT
        font = _fit_font(text, bar_width, budget, preferred_font_size(scale), scale)
        if font is None:
            minimum = minimum_height(scale, with_text=True)
            raise DimensionsTooSmallError(
                f"height={height} is too small for a {scale}px-module barcode with text; "
                f"the minimum is {minimum} pixels (or {minimum_height(scale, False)} with text=false).",
                minimum=minimum,
            )
        text_block = _text_block_height(font, scale)

    bar_height = height - 2 * margin - text_block
    if bar_height < MIN_BAR_HEIGHT:
        minimum = minimum_height(scale, with_text=False)
        raise DimensionsTooSmallError(
            f"height={height} is too small for a {scale}px-module barcode; "
            f"the minimum is {minimum} pixels.",
            minimum=minimum,
        )

    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)

    x = (width - symbol_width) // 2 + quiet
    bar_top = margin
    bar_bottom = margin + bar_height - 1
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
